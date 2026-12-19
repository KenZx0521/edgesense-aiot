#include <string.h>
#include <zephyr/ztest.h>
#include "reporting.h"

static struct es_reports reports;
static struct es_frame frame;
static const float means[ES_CHANNELS];
static const struct es_cycle full = {.run = 7, .cycle = 1, .complete = true, .unique = ES_SECONDS};
static const char boost[] = "{\"cmd_id\":\"c104\",\"run_id\":7,\"cycle_id\":1,"
	"\"action\":\"BOOST\",\"interval_ms\":1000,\"duration_s\":30,\"ttl_ms\":10000}";
static bool led, fault;
static unsigned int writes;

int es_led_read(void)
{
	return led;
}

bool es_led_set(bool on)
{
	writes++;
	if (fault) {
		return false;
	}
	led = on;
	return true;
}

static void prepare(void *unused)
{
	ARG_UNUSED(unused);
	memset(&reports, 0, sizeof(reports));
	frame.run = 7;
	frame.cycle = 1;
	led = fault = false;
	writes = 0;
	for (int sec = 0; sec <= 10; sec++) {
		frame.sec = 49 + sec;
		es_report_frame(&reports, &frame, means, sec * 1000);
		es_report_tick(&reports, sec * 1000);
	}
	es_report_cycle(&reports, &full, 10000);
}

ZTEST(reporting, test_offline_cadence_and_retries)
{
	es_report_command(&reports, boost, strlen(boost), 10000);
	zassert_true(led);
	/* No queue draining, PUBACK or external timer for the entire boost. */
	frame.cycle++;
	for (int sec = 1; sec <= 45; sec++) {
		int now = 10000 + sec * 1000;

		frame.sec = sec - 1;
		es_report_frame(&reports, &frame, means, now);
		if (sec == 2 || sec == 30 || sec == 31) {
			es_report_command(&reports, boost, strlen(boost), now);
		}
		es_report_tick(&reports, now);
		zassert_equal(led, sec < 30);
	}
	zassert_equal(writes, 2);
	zassert_equal(reports.queue.dropped, 0);
	int applied = 0, restored = 0, normal = 0, fast = 0;

	for (size_t i = 0; i < reports.queue.count; i++) {
		const struct es_message *m = &reports.queue.items[i];

		if (m->kind == TELEMETRY) {
			bool active = m->uptime > 10000 && m->uptime < 40000;

			zassert_equal(m->led, active);
			zassert_equal(m->led_activations, m->uptime > 10000);
			zassert_equal(m->interval, active ? 1000 : 5000);
			fast += active;
			normal += !active;
		} else if (m->kind == ACK) {
			char json[192];

			zassert_true(es_json(json, sizeof(json), m, true) > 0);
			if (m->ack.status == ES_ACK_RESTORED) {
				restored++;
				zassert_equal(strcmp(json, "{\"cmd_id\":\"c104\",\"run_id\":7,"
					"\"status\":\"restored\",\"interval_ms\":5000,\"uptime_ms\":40000}"), 0);
			} else {
				applied++;
				zassert_equal(strcmp(json, "{\"cmd_id\":\"c104\",\"run_id\":7,"
					"\"status\":\"applied\",\"interval_ms\":1000,\"uptime_ms\":10000}"), 0);
			}
		}
	}
	zassert_equal(applied, 4);
	zassert_equal(restored, 1);
	zassert_equal(fast, 29);
	zassert_equal(normal, 5);
}

ZTEST(reporting, test_idle_timeout)
{
	es_report_command(&reports, boost, strlen(boost), 10001);
	es_report_tick(&reports, 40000);
	zassert_true(led);
	es_report_tick(&reports, 40018);
	const struct es_message *m = &reports.queue.items[reports.queue.count - 1];

	zassert_equal(m->kind, ACK);
	zassert_equal(m->ack.status, ES_ACK_RESTORED);
	zassert_equal(m->ack.uptime_ms, 40018);
	es_report_tick(&reports, 50000);
	zassert_false(led);
	zassert_equal(writes, 2);
}

ZTEST(reporting, test_gpio_failure_and_run_change)
{
	fault = true;
	es_report_command(&reports, boost, strlen(boost), 10000);
	zassert_equal(reports.queue.items[reports.queue.count - 1].ack.status, ES_ACK_REJECTED);
	zassert_equal(reports.commands.restore_ms, 0);
	fault = false;
	es_report_command(&reports, boost, strlen(boost), 11000);
	zassert_true(led);
	frame.run++;
	fault = true;
	es_report_frame(&reports, &frame, means, 12000);
	zassert_true(led);
	fault = false;
	es_report_tick(&reports, 12025);
	zassert_false(led);
	zassert_equal(reports.queue.items[reports.queue.count - 1].ack.status, ES_ACK_RESTORED);
	zassert_equal(reports.queue.items[reports.queue.count - 1].ack.run_id, 7);
	es_report_command(&reports, boost, strlen(boost), 13000);
	zassert_equal(reports.queue.items[reports.queue.count - 1].ack.status, ES_ACK_REJECTED);
	zassert_false(led);
}

ZTEST_SUITE(reporting, NULL, NULL, prepare, NULL, NULL);
