#include <string.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/ztest.h>
#include "commands.h"

extern const uint8_t wire_policy[], end_policy[], wire_timeline[], end_timeline[];
extern const uint8_t wire_gap[], wire_golden[];

static const struct es_cycle complete = {
	.run = 7, .cycle = 412, .complete = true, .unique = ES_SECONDS,
};

static void run_cases(const uint8_t *p, const uint8_t *end, bool independent)
{
	static const char *const decisions[] = {
		[ES_INVALID] = "invalid", [ES_REJECTED] = "reject",
		[ES_APPLIED] = "apply", [ES_REPLAY] = "replay",
	};
	struct es_commands state = {0};
	const uint8_t *first = p;
	unsigned int applied = 0;

	while (p < end) {
		if (independent || p == first) {
			state = (struct es_commands){0};
			es_command_run(&state, 7);
			es_command_cycle(&state, &complete, 60000);
		}
		zassert_true(end - p > 4);
		uint32_t now = sys_get_le32(p);
		const char *json = (const char *)(p + 4);
		const uint8_t *last = memchr(p + 4, 0, end - p - 4);
		struct es_ack ack;
		char reply[192];

		zassert_not_null(last);
		enum es_decision result = es_command_receive(&state, json, last - (p + 4),
							     now, &ack);

		zassert_not_equal(result, ES_INVALID);
		zassert_true(es_ack_json(reply, sizeof(reply), &ack) > 0);
		applied += result == ES_APPLIED;
		printk("COMMAND %s %u %u %u %u %s %s %u %u %s\n",
		       independent ? "policy" : "timeline", state.run, state.cycle,
		       (uint32_t)state.ended_ms, now, json, decisions[result],
		       es_command_interval(&state, now), (uint32_t)state.restore_ms, reply);
		p = last + 1;
	}
	if (!independent) {
		zassert_equal(applied, 1);
		zassert_equal(state.restore_ms, 93200);
	}
}

ZTEST(commands, test_policy)
{
	run_cases(wire_policy, end_policy, true);
}

ZTEST(commands, test_timeline)
{
	run_cases(wire_timeline, end_timeline, false);
}

static struct es_commands live;

static void frame_received(const struct es_frame *frame)
{
	es_command_run(&live, frame->run);
}

static void closed(const struct es_cycle *cycle)
{
	es_command_cycle(&live, cycle, 120000);
}

ZTEST(commands, test_uart_window)
{
	static struct es_parser parser;
	static const char cmd[] = "{\"cmd_id\":\"test\",\"run_id\":2,\"cycle_id\":2,"
		"\"action\":\"BOOST\",\"interval_ms\":1000,\"duration_s\":30,\"ttl_ms\":10000}";
	struct es_ack ack;

	live = (struct es_commands){0};
	es_init(&parser, frame_received, closed);
	/* Cycle 1 lacks second 24. Cycle 2 is still one frame short. */
	es_feed(&parser, wire_gap, 118 * ES_SIZE);
	zassert_false(live.complete);
	zassert_equal(es_command_receive(&live, cmd, sizeof(cmd) - 1, 119000, &ack), ES_REJECTED);
	es_feed(&parser, wire_gap + 118 * ES_SIZE, ES_SIZE);
	zassert_equal(live.cycle, 2);
	zassert_equal(live.ended_ms, 120000);
	es_command_cycle(&live, &parser.current, 129000);
	zassert_equal(es_command_receive(&live, cmd, sizeof(cmd) - 1, 130001, &ack), ES_REJECTED);
	zassert_equal(live.restore_ms, 0);

	/* The very first valid frame of another run invalidates the old window. */
	struct es_cycle old = parser.current;

	es_feed(&parser, wire_golden, ES_SIZE);
	es_command_cycle(&live, &old, 131000);
	zassert_false(live.complete);
	zassert_equal(live.run, 1);
}

ZTEST(commands, test_clock_and_next_cycle)
{
	const int64_t end = (int64_t)UINT32_MAX - 100;
	static const char first[] = "{\"cmd_id\":\"c104\",\"run_id\":7,\"cycle_id\":412,"
		"\"action\":\"BOOST\",\"interval_ms\":1000,\"duration_s\":30,\"ttl_ms\":10000}";
	char second[] = "{\"cmd_id\":\"c104\",\"run_id\":7,\"cycle_id\":413,"
		"\"action\":\"BOOST\",\"interval_ms\":1000,\"duration_s\":30,\"ttl_ms\":10000}";
	struct es_commands state = {0};
	struct es_ack ack;
	struct es_cycle next = complete;

	es_command_run(&state, 7);
	es_command_cycle(&state, &complete, end);
	zassert_equal(es_command_receive(&state, first, strlen(first), end - 1, &ack), ES_REJECTED);
	zassert_equal(es_command_receive(&state, first, strlen(first), end + 10000, &ack), ES_APPLIED);
	zassert_equal(ack.uptime_ms, end + 10000);
	zassert_equal(state.restore_ms, end + 40000);
	zassert_equal(es_command_interval(&state, end + 40000), 5000);

	next.cycle++;
	es_command_cycle(&state, &next, end + 60000);
	es_command_cycle(&state, &complete, end + 60000);
	zassert_equal(es_command_receive(&state, first, strlen(first), end + 60000, &ack),
		      ES_REJECTED);
	zassert_equal(es_command_receive(&state, second, sizeof(second) - 1, end + 60000, &ack),
		      ES_REJECTED);
	memcpy(strstr(second, "c104"), "c105", 4);
	zassert_equal(es_command_receive(&state, second, sizeof(second) - 1, end + 60000, &ack),
		      ES_APPLIED);
	es_command_run(&state, 8);
	zassert_false(state.complete);
	zassert_equal(es_command_interval(&state, end + 60001), 5000);
}

ZTEST_SUITE(commands, NULL, NULL, NULL, NULL, NULL);
