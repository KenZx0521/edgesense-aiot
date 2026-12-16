#include <zephyr/ztest.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/crc.h>
#include "uart_v1.h"

extern const uint8_t wire_golden[];
static struct es_parser parser;
static struct es_frame received;
static unsigned int count;

static void capture(const struct es_frame *frame)
{
	received = *frame;
	count++;
}

ZTEST(uart, test_golden)
{
	es_init(&parser, capture, NULL);
	count = 0;
	es_feed(&parser, wire_golden, ES_SIZE);
	zassert_equal(count, 1);
	zassert_equal(received.run, 1);
	zassert_equal(received.cycle, 1);
	zassert_equal(received.sec, 0);
	zassert_equal(received.crc, 0x88d91ff3);
	for (size_t i = 0; i < ES_VALUES; i++) {
		float expected = i < 300 ? 1 + i / 100 : i < 310 ? 4 : i - 305;

		zassert_equal(received.values[i], expected, "sample %u", (unsigned int)i);
	}
	uint8_t receipt[ES_RECEIPT_SIZE];

	es_receipt(&received, receipt);
	printk("RECEIPT ");
	for (size_t i = 0; i < sizeof(receipt); i++) {
		printk("%02x", receipt[i]);
	}
	printk("\n");
}

#define VECTOR(name) extern const uint8_t wire_##name[], end_##name[]
VECTOR(replay);
VECTOR(reject);
VECTOR(gap);
VECTOR(duplicate);
VECTOR(second);
VECTOR(crc);

ZTEST(uart, test_reject_and_resync)
{
	static const uint8_t noise[] = {'x', 'E', 'E', 0, 'E'};

	es_init(&parser, capture, NULL);
	count = 0;
	es_feed(&parser, wire_reject, end_reject - wire_reject);
	zassert_equal(count, 0);
	for (int i = ES_VERSION_ERROR; i <= ES_CRC; i++) {
		zassert_equal(parser.rejected[i], 1, "reason %d", i);
	}
	printk("REJECT version=%u second=%u length=%u reserved=%u crc=%u\n",
	       parser.rejected[ES_VERSION_ERROR], parser.rejected[ES_SECOND],
	       parser.rejected[ES_LENGTH], parser.rejected[ES_RESERVED], parser.rejected[ES_CRC]);

	/* A truncated frame consumes part of the next header before CRC failure. */
	es_feed(&parser, noise, sizeof(noise));
	es_feed(&parser, wire_golden, ES_SIZE - 7);
	for (size_t i = 0; i < ES_SIZE; i++) {
		es_feed(&parser, wire_golden + i, 1);
	}
	zassert_equal(count, 1);
	zassert_equal(received.crc, 0x88d91ff3);
}

static struct es_cycle cycles[2];
static uint8_t first_sec[2];
static unsigned int closed;
static int last_index;

static void verify_frame(const struct es_frame *frame)
{
	uint8_t reply[ES_RECEIPT_SIZE];

	zassert_equal(frame->run, 2);
	zassert_true(frame->cycle == 1 || frame->cycle == 2);
	int index = (frame->cycle - 1) * ES_SECONDS + frame->sec;

	zassert_true(index > last_index && index < 120, "unexpected order %d", index);
	if (first_sec[frame->cycle - 1] == 0xff) {
		first_sec[frame->cycle - 1] = frame->sec;
	}
	es_receipt(frame, reply);
	zassert_mem_equal(reply + 18, wire_replay + index * ES_SIZE, ES_SIZE, "index %d", index);
	last_index = index;
	count++;
}

static void capture_cycle(const struct es_cycle *cycle)
{
	zassert_true(closed < 2);
	cycles[closed++] = *cycle;
}

ZTEST(uart, test_run_boundary)
{
	uint8_t changed[ES_SIZE];

	es_init(&parser, capture, capture_cycle);
	closed = count = 0;
	es_feed(&parser, wire_golden, ES_SIZE);

	/* Same second with a changed value and a valid CRC is a conflict. */
	memcpy(changed, wire_golden, ES_SIZE);
	changed[16] ^= 1;
	sys_put_le32(crc32_ieee(changed, ES_SIZE - 4), changed + ES_SIZE - 4);
	es_feed(&parser, changed, ES_SIZE);
	zassert_equal(parser.rejected[ES_CONFLICT], 1);
	zassert_equal(parser.duplicates, 0);

	/* Invalid frames from a different run cannot close the active cycle. */
	sys_put_le32(2, changed + 4);
	sys_put_le32(0x7fc00000, changed + 16);
	sys_put_le32(crc32_ieee(changed, ES_SIZE - 4), changed + ES_SIZE - 4);
	es_feed(&parser, changed, ES_SIZE);
	zassert_equal(parser.rejected[ES_NONFINITE], 1);
	zassert_equal(closed, 0);
	zassert_equal(count, 1);

	es_feed(&parser, wire_replay, ES_SIZE);
	zassert_equal(count, 2);
	zassert_equal(closed, 1);
	zassert_equal(cycles[0].run, 1);
	es_finish(&parser);
	zassert_equal(closed, 2);
	zassert_equal(cycles[1].run, 2);
	zassert_equal(cycles[1].unique, 1);
	zassert_equal(cycles[1].missing, BIT64(60) - 2);
}

/* Chunk sizes deliberately cross header, payload, CRC and frame boundaries. */
static void stream(const char *name, const uint8_t *data, size_t size, size_t chunk,
		   bool missing, enum es_error error, unsigned int duplicates)
{
	static const size_t cuts[] = {1, 2, 13, 89, 2017, 3, 1023, 1, 2535};
	size_t cut = 0;

	es_init(&parser, verify_frame, capture_cycle);
	closed = count = 0;
	last_index = -1;
	memset(first_sec, 0xff, sizeof(first_sec));
	while (size) {
		size_t step = chunk ? chunk : cuts[cut++ % ARRAY_SIZE(cuts)];
		size_t len = MIN(step, size);

		es_feed(&parser, data, len);
		data += len;
		size -= len;
	}
	es_finish(&parser);
	zassert_equal(closed, 2);
	zassert_equal(parser.duplicates, duplicates);
	zassert_equal(count, 120 - missing);
	for (int i = 1; i < ES_ERRORS; i++) {
		zassert_equal(parser.rejected[i], i == error, "%s reason %d", name, i);
	}
	for (int i = 0; i < 2; i++) {
		const struct es_cycle *c = &cycles[i];
		bool gap = i == 0 && missing;

		zassert_equal(c->run, 2);
		zassert_equal(c->cycle, i + 1);
		zassert_equal(first_sec[i], 0);
		zassert_equal(c->missing, gap ? BIT64(24) : 0);
		zassert_equal(c->unique, 60 - gap);
		zassert_equal(c->complete, !gap);
	}
	printk("CASE %s %u %u %u %u %u %u %u %u %u\n", name, count, parser.duplicates,
	       parser.rejected[ES_SECOND], parser.rejected[ES_CRC], cycles[0].unique,
	       cycles[0].complete, (uint32_t)cycles[0].missing, first_sec[1], cycles[1].unique);
}

#define RUN(name, missing, error, duplicates) \
	stream(#name, wire_##name, end_##name - wire_##name, 0, missing, error, duplicates)

ZTEST(uart, test_chunks)
{
	size_t size = end_replay - wire_replay;

	stream("whole", wire_replay, size, ES_SIZE, false, ES_OK, 0);
	stream("split", wire_replay, size, 0, false, ES_OK, 0);
	stream("paired", wire_replay, size, 2 * ES_SIZE, false, ES_OK, 0);
}

ZTEST(uart, test_recovery)
{
	RUN(gap, true, ES_OK, 0);
	RUN(duplicate, false, ES_OK, 1);
	RUN(second, true, ES_SECOND, 0);
	RUN(crc, true, ES_CRC, 0);
}

ZTEST_SUITE(uart, NULL, NULL, NULL, NULL, NULL);
