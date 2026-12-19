#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/net/net_if.h>
#include <zephyr/net/dhcpv4.h>
#include <zephyr/net/mqtt.h>
#include <zephyr/net/socket.h>
#include "commands.h"
#include "mqtt_config.h"
#include "messages.h"
#include "publisher.h"

#define ROOT "edgesense/v1/" ES_DEVICE "/"

static struct es_queue queue;
K_MUTEX_DEFINE(lock);
static struct es_message latest;
static struct es_commands commands;
static uint32_t last_report, last_status;
static bool fresh;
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

/* The UART thread owns latest and commands, and never waits for a socket. */
void es_publish_frame(const struct es_frame *frame, const float means[ES_CHANNELS])
{
	es_command_run(&commands, frame->run);
	if (frame->run < 3) {
		/* Diagnostic runs invalidate the previous command window too. */
		fresh = false;
		latest.run = frame->run;
		return;
	}
	if (latest.run != frame->run) {
		last_report = k_uptime_get_32();
	}
	latest.kind = TELEMETRY;
	latest.run = frame->run;
	latest.cycle = frame->cycle;
	latest.sec = frame->sec;
	memcpy(latest.means, means, sizeof(latest.means));
	fresh = true;
}

void es_publish_cycle(const struct es_cycle *cycle)
{
	int64_t now = k_uptime_get();
	struct es_message m = {
		.kind = CYCLE, .run = cycle->run, .cycle = cycle->cycle,
		.uptime = (uint32_t)now, .missing = cycle->missing,
	};

	es_command_cycle(&commands, cycle, now);
	if (cycle->complete) {
		memcpy(m.features, cycle->features, sizeof(m.features));
	}
	k_mutex_lock(&lock, K_FOREVER);
	es_enqueue(&queue, &m);
	k_mutex_unlock(&lock);
}

void es_tick(void)
{
	int64_t uptime = k_uptime_get();
	uint32_t now = (uint32_t)uptime;

	k_mutex_lock(&lock, K_FOREVER);
	if (fresh && now - last_report >= es_command_interval(&commands, uptime)) {
		latest.uptime = now;
		latest.interval = now - last_report;
		last_report = now;
		fresh = false;
		es_enqueue(&queue, &latest);
	}
	if (now - last_status >= 10000) {
		struct es_message status = {
			.kind = STATUS, .uptime = now, .queued = queue.count,
			.dropped = queue.dropped,
		};

		last_status = now;
		es_enqueue(&queue, &status);
	}
	k_mutex_unlock(&lock);
}

static void event(struct mqtt_client *c, const struct mqtt_evt *evt)
{
	ARG_UNUSED(c);
	if (evt->result || evt->type == MQTT_EVT_DISCONNECT) {
		failed = true;
	} else if (evt->type == MQTT_EVT_CONNACK) {
		k_mutex_lock(&lock, K_FOREVER);
		backlog = queue.sequence;
		k_mutex_unlock(&lock);
		atomic_set(&connected, 1);
	} else if (evt->type == MQTT_EVT_PUBACK && evt->param.puback.message_id == packet_id) {
		k_mutex_lock(&lock, K_FOREVER);
		es_acked(&queue);
		k_mutex_unlock(&lock);
	}
}

static int publish(const struct es_message *m)
{
	static const struct mqtt_utf8 topics[] = {
		[TELEMETRY] = MQTT_UTF8_LITERAL(ROOT "telemetry"),
		[CYCLE] = MQTT_UTF8_LITERAL(ROOT "cycle"),
		[STATUS] = MQTT_UTF8_LITERAL(ROOT "status"),
	};
	int len = es_json(payload, sizeof(payload), m, m->seq <= backlog);

	if (len < 0) {
		return -EMSGSIZE;
	}
	if (++packet_id == 0) {
		packet_id++;
	}
	struct mqtt_publish_param p = {
		.message.topic = {.topic = topics[m->kind], .qos = MQTT_QOS_1_AT_LEAST_ONCE},
		.message.payload = {.data = (uint8_t *)payload, .len = len},
		.message_id = packet_id,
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
		if (!queue.pending) {
			deadline = k_uptime_get() + 5000;
			if (queue.count) {
				queue.pending = true;
				m = queue.items[0];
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
	queue.pending = false; /* keep head for replay after reconnect */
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
