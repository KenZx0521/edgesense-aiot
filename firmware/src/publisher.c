#include <string.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/dhcpv4.h>
#include <zephyr/net/mqtt.h>
#include <zephyr/net/socket.h>
#include "mqtt_config.h"
#include "reporting.h"
#include "publisher.h"

#define ROOT "edgesense/v1/" ES_DEVICE "/"

static const struct gpio_dt_spec led = GPIO_DT_SPEC_GET(DT_ALIAS(led0), gpios);
static const struct mqtt_topic command_topic = {
	.topic = MQTT_UTF8_LITERAL(ROOT "cmd"), .qos = MQTT_QOS_1_AT_LEAST_ONCE,
};
static struct es_reports reports;
K_MUTEX_DEFINE(lock);
static atomic_t connected;
static bool failed;
static uint16_t packet_id;
static uint32_t backlog;
static struct mqtt_client client;
static struct net_sockaddr_in broker;
static uint8_t rx[512], tx[1280];
static char payload[ES_JSON_SIZE];

void es_network_info(uint8_t info[6])
{
	struct net_if *iface = net_if_get_default();
	struct net_in_addr *ip = net_if_ipv4_get_global_addr(iface, NET_ADDR_PREFERRED);

	info[0] = net_if_is_carrier_ok(iface);
	info[1] = atomic_get(&connected);
	if (ip) {
		memcpy(info + 2, ip, 4);
	}
}

int es_led_read(void)
{
	return gpio_pin_get_dt(&led);
}

bool es_led_set(bool on)
{
	return gpio_pin_set_dt(&led, on) == 0 && es_led_read() == on;
}

int es_led_init(void)
{
	if (!gpio_is_ready_dt(&led)) {
		return -ENODEV;
	}
	return gpio_pin_configure_dt(&led, GPIO_OUTPUT_INACTIVE);
}

void es_publish_frame(const struct es_frame *frame, const float means[ES_CHANNELS])
{
	k_mutex_lock(&lock, K_FOREVER);
	es_report_frame(&reports, frame, means, k_uptime_get());
	k_mutex_unlock(&lock);
}

void es_publish_cycle(const struct es_cycle *cycle)
{
	k_mutex_lock(&lock, K_FOREVER);
	es_report_cycle(&reports, cycle, k_uptime_get());
	k_mutex_unlock(&lock);
}

void es_tick(void)
{
	k_mutex_lock(&lock, K_FOREVER);
	es_report_tick(&reports, k_uptime_get());
	k_mutex_unlock(&lock);
}

static uint16_t next_id(void)
{
	if (++packet_id == 0) {
		packet_id++;
	}
	return packet_id;
}

static int receive_command(struct mqtt_client *c, const struct mqtt_publish_param *p)
{
	const struct mqtt_topic *topic = &p->message.topic;
	size_t len = p->message.payload.len;
	bool qos1 = topic->qos == MQTT_QOS_1_AT_LEAST_ONCE;
	bool accept = atomic_get(&connected) && qos1 && !p->retain_flag &&
		      topic->topic.size == command_topic.topic.size &&
		      !memcmp(topic->topic.utf8, command_topic.topic.utf8, topic->topic.size) &&
		      len <= sizeof(payload);

	/* Drain even an ignored publication before reading the next MQTT packet.
	 * Never hold the reporting lock while waiting for a socket.
	 */
	for (size_t left = len; left;) {
		size_t n = MIN(left, sizeof(payload));
		int rc = mqtt_readall_publish_payload(c, (uint8_t *)payload, n);

		if (rc) {
			return rc;
		}
		left -= n;
	}
	if (accept) {
		k_mutex_lock(&lock, K_FOREVER);
		es_report_command(&reports, payload, len, k_uptime_get());
		k_mutex_unlock(&lock);
	}
	if (qos1) {
		struct mqtt_puback_param ack = {.message_id = p->message_id};

		return mqtt_publish_qos1_ack(c, &ack);
	}
	return 0;
}

static void event(struct mqtt_client *c, const struct mqtt_evt *evt)
{
	if (evt->result || evt->type == MQTT_EVT_DISCONNECT) {
		failed = true;
	} else if (evt->type == MQTT_EVT_CONNACK) {
		struct mqtt_subscription_list sub = {
			.list = &command_topic, .list_count = 1, .message_id = next_id(),
		};

		failed = mqtt_subscribe(c, &sub) != 0;
	} else if (evt->type == MQTT_EVT_SUBACK) {
		const struct mqtt_suback_param *sub = &evt->param.suback;

		if (sub->message_id != packet_id || sub->return_codes.len != 1 ||
		    sub->return_codes.data[0] != MQTT_QOS_1_AT_LEAST_ONCE) {
			failed = true;
			return;
		}
		k_mutex_lock(&lock, K_FOREVER);
		backlog = reports.queue.sequence;
		k_mutex_unlock(&lock);
		atomic_set(&connected, 1);
	} else if (evt->type == MQTT_EVT_PUBLISH) {
		failed = receive_command(c, &evt->param.publish) != 0;
	} else if (evt->type == MQTT_EVT_PUBACK && evt->param.puback.message_id == packet_id) {
		k_mutex_lock(&lock, K_FOREVER);
		es_acked(&reports.queue);
		k_mutex_unlock(&lock);
	}
}

static int publish(const struct es_message *m)
{
	static const struct mqtt_utf8 topics[] = {
		[TELEMETRY] = MQTT_UTF8_LITERAL(ROOT "telemetry"),
		[CYCLE] = MQTT_UTF8_LITERAL(ROOT "cycle"),
		[STATUS] = MQTT_UTF8_LITERAL(ROOT "status"),
		[ACK] = MQTT_UTF8_LITERAL(ROOT "ack"),
	};
	int len = es_json(payload, sizeof(payload), m, m->seq <= backlog);

	if (len < 0) {
		return -EMSGSIZE;
	}
	struct mqtt_publish_param p = {
		.message.topic = {.topic = topics[m->kind], .qos = MQTT_QOS_1_AT_LEAST_ONCE},
		.message.payload = {.data = (uint8_t *)payload, .len = len},
		.message_id = next_id(),
	};

	return mqtt_publish(&client, &p);
}

static void session(void)
{
	static struct mqtt_utf8 user = MQTT_UTF8_LITERAL(ES_DEVICE);
	static struct mqtt_utf8 password = MQTT_UTF8_LITERAL(ES_PASSWORD);

	mqtt_client_init(&client);
	client.broker = &broker;
	client.client_id = user;
	client.user_name = &user;
	client.password = &password;
	client.evt_cb = event;
	client.protocol_version = MQTT_VERSION_3_1_1;
	client.transport.type = MQTT_TRANSPORT_NON_SECURE;
	client.rx_buf = rx;
	client.rx_buf_size = sizeof(rx);
	client.tx_buf = tx;
	client.tx_buf_size = sizeof(tx);
	failed = false;
	if (mqtt_connect(&client)) {
		return;
	}
	struct zsock_pollfd fd = {.fd = client.transport.tcp.sock, .events = ZSOCK_POLLIN};
	int64_t deadline = k_uptime_get() + 5000;

	while (!failed && k_uptime_get() < deadline) {
		int rc = zsock_poll(&fd, 1, 50);

		if (rc < 0 || (rc && (!(fd.revents & ZSOCK_POLLIN) || mqtt_input(&client)))) {
			break;
		}
		if (failed || !atomic_get(&connected)) {
			continue;
		}
		rc = mqtt_live(&client);
		if (rc && rc != -EAGAIN) {
			break;
		}
		struct es_message m;
		bool send = false;

		k_mutex_lock(&lock, K_FOREVER);
		if (!reports.queue.pending) {
			deadline = k_uptime_get() + 5000;
			if (reports.queue.count) {
				reports.queue.pending = true;
				m = reports.queue.items[0];
				send = true;
			}
		}
		k_mutex_unlock(&lock);
		if (send && publish(&m)) {
			break;
		}
	}
	mqtt_abort(&client);
	k_mutex_lock(&lock, K_FOREVER);
	reports.queue.pending = false; /* keep head for replay after reconnect */
	k_mutex_unlock(&lock);
}

static void network(void *a, void *b, void *c)
{
	struct net_if *iface = net_if_get_default();
	int delay = 1;

	net_dhcpv4_start(iface);
	broker.sin_family = NET_AF_INET;
	broker.sin_port = net_htons(1883);
	net_addr_pton(NET_AF_INET, ES_BROKER, &broker.sin_addr);
	while (true) {
		if (net_if_is_carrier_ok(iface) &&
		    net_if_ipv4_get_global_addr(iface, NET_ADDR_PREFERRED)) {
			session();
			if (atomic_clear(&connected)) {
				delay = 1;
			}
			k_sleep(K_SECONDS(delay));
			delay = MIN(8, delay * 2);
		} else {
			k_sleep(K_MSEC(250));
		}
	}
}

K_THREAD_DEFINE(mqtt_thread, 8192, network, NULL, NULL, NULL, 7, 0, 0);
