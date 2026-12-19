#include <string.h>
#include <soc.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/crc.h>
#include <zephyr/sys/ring_buffer.h>
#include "publisher.h"

static const struct device *const vcp = DEVICE_DT_GET(DT_ALIAS(edgesense_uart));
static struct es_parser parser;
static uint8_t reply[ES_RECEIPT_SIZE];
static volatile uint32_t dropped_bytes, overflows, peak;
RING_BUF_DECLARE(rx, 4096);
K_SEM_DEFINE(available, 0, 1);

/* H753 little-endian TX trailer for live runs. CRC covers all preceding bytes. */
struct stack_sample {
	char name[16];
	uint32_t size, unused;
};

static struct {
	uint32_t sequence, uptime_ms, cpu_hz, cycles, peak, overflows, dropped;
	uint32_t unique, complete, cache, threads;
	struct stack_sample stacks[6];
	float features[ES_FEATURES];
	uint32_t crc;
} sample;

BUILD_ASSERT(sizeof(sample) == 288);

static void receive(const struct device *dev, void *user_data)
{
	uint8_t data[32];

	ARG_UNUSED(user_data);
	uart_irq_update(dev);
	while (uart_irq_rx_ready(dev)) {
		int n = uart_fifo_read(dev, data, sizeof(data));

		if (n <= 0) {
			break;
		}
		uint32_t written = ring_buf_put(&rx, data, n);

		if (written < n) {
			overflows++;
			dropped_bytes += n - written;
		}
		peak = MAX(peak, ring_buf_size_get(&rx));
		k_sem_give(&available);
		uart_irq_update(dev);
	}
}

#ifndef CONFIG_MQTT_LIB
static void stack_usage(const struct k_thread *thread, void *arg)
{
	ARG_UNUSED(arg);
	uint32_t i = sample.threads++;

	if (i < ARRAY_SIZE(sample.stacks)) {
		struct stack_sample *s = &sample.stacks[i];
		size_t unused;

		strncpy(s->name, k_thread_name_get((k_tid_t)thread), sizeof(s->name) - 1);
		s->size = thread->stack_info.size;
		s->unused = k_thread_stack_space_get(thread, &unused) == 0 ? unused : 0;
	}
}

#endif

static void send_bytes(const void *buffer, size_t size)
{
	const uint8_t *bytes = buffer;

	for (size_t i = 0; i < size; i++) {
		uart_poll_out(vcp, bytes[i]);
	}
}

static void acknowledge(const struct es_frame *frame)
{
	es_receipt(frame, reply);
	sample.sequence++;
#ifdef CONFIG_MQTT_LIB
	es_publish_frame(frame, parser.stats.seconds[frame->sec]);
#endif
}

#ifdef CONFIG_MQTT_LIB
static void cycle_result(const struct es_cycle *cycle)
{
	if (cycle->run >= 3) {
		es_publish_cycle(cycle);
	}
}

static void report(void)
{
	uint8_t info[6] = {0};

	es_network_info(info);
	send_bytes(info, sizeof(info));
}
#else
static void report(void)
{
	sample.uptime_ms = k_uptime_get_32();
	sample.cpu_hz = SystemCoreClock;
	sample.cache = SCB->CCR & (SCB_CCR_DC_Msk | SCB_CCR_IC_Msk);
	sample.peak = peak;
	sample.overflows = overflows;
	sample.dropped = dropped_bytes;
	sample.unique = parser.current.unique;
	sample.complete = parser.current.complete;
	memcpy(sample.features, parser.current.features, sizeof(sample.features));
	sample.threads = 0;
	k_thread_foreach(stack_usage, NULL);
	sample.crc = crc32_ieee((const uint8_t *)&sample, sizeof(sample) - 4);
	send_bytes(&sample, sizeof(sample));
}

#endif

int main(void)
{
	uint8_t data[256];

	if (!device_is_ready(vcp)) {
		return -ENODEV;
	}
	SystemCoreClockUpdate();
	CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
	DWT->CYCCNT = 0;
	DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
#ifdef CONFIG_MQTT_LIB
	if (es_led_init()) {
		return -ENODEV;
	}
	es_init(&parser, acknowledge, cycle_result);
#else
	es_init(&parser, acknowledge, NULL);
#endif
	int rc = uart_irq_callback_user_data_set(vcp, receive, NULL);

	if (rc < 0) {
		return rc;
	}
	uart_irq_rx_enable(vcp);
	while (true) {
#ifdef CONFIG_MQTT_LIB
		k_sem_take(&available, K_MSEC(25));
		es_tick();
#else
		k_sem_take(&available, K_FOREVER);
#endif
		uint32_t n;

		/* Stop at each frame boundary so the next receipt cannot overwrite this one. */
		while ((n = ring_buf_get(&rx, data, MIN(sizeof(data), ES_SIZE - parser.used)))) {
			uint32_t previous = sample.sequence;
			uint32_t start = DWT->CYCCNT;

			es_feed(&parser, data, n);
			sample.cycles += DWT->CYCCNT - start;
			if (sample.sequence != previous) {
				send_bytes(reply, sizeof(reply));
				if (parser.frame.run >= 3) {
					report();
				}
#ifdef CONFIG_MQTT_LIB
				es_tick(); /* Also service the deadline during continuous UART traffic. */
#endif
				sample.cycles = 0;
			}
		}
	}
}
