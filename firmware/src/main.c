#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/ring_buffer.h>
#include "uart_v1.h"

static const struct device *const vcp = DEVICE_DT_GET(DT_ALIAS(edgesense_uart));
static struct es_parser parser;
static uint8_t reply[ES_RECEIPT_SIZE];
static volatile uint32_t dropped_bytes;
static volatile struct es_cycle last_cycle;
RING_BUF_DECLARE(rx, 4096);
K_SEM_DEFINE(available, 0, 1);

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
		dropped_bytes += n - ring_buf_put(&rx, data, n);
		k_sem_give(&available);
		uart_irq_update(dev);
	}
}

static void acknowledge(const struct es_frame *frame)
{
	es_receipt(frame, reply);
	for (size_t i = 0; i < sizeof(reply); i++) {
		uart_poll_out(vcp, reply[i]);
	}
}

static void record_cycle(const struct es_cycle *cycle)
{
	last_cycle = *cycle;
}

int main(void)
{
	uint8_t data[256];

	if (!device_is_ready(vcp)) {
		return -ENODEV;
	}
	es_init(&parser, acknowledge, record_cycle);
	int rc = uart_irq_callback_user_data_set(vcp, receive, NULL);

	if (rc < 0) {
		return rc;
	}
	uart_irq_rx_enable(vcp);
	while (true) {
		k_sem_take(&available, K_FOREVER);
		uint32_t n;

		while ((n = ring_buf_get(&rx, data, sizeof(data))) != 0) {
			es_feed(&parser, data, n);
		}
	}
}
