#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include "messages.h"

static void remove_at(struct es_queue *q, unsigned int i)
{
	q->count--;
	memmove(q->items + i, q->items + i + 1, (q->count - i) * sizeof(q->items[0]));
}

void es_enqueue(struct es_queue *q, struct es_message *m)
{
	/* Keep the unacknowledged head stable. Reserve eight slots for events. */
	if (q->count >= (m->kind == TELEMETRY ? ES_CAPACITY - 8 : ES_CAPACITY)) {
		unsigned int i = q->pending ? 1 : 0;

		q->dropped++;
		while (i < q->count && q->items[i].kind != TELEMETRY) {
			i++;
		}
		if (i == q->count) {
			return;
		}
		remove_at(q, i);
	}
	m->seq = ++q->sequence;
	q->items[q->count++] = *m;
}

void es_acked(struct es_queue *q)
{
	if (q->pending) {
		remove_at(q, 0);
		q->pending = false;
	}
}

#define APPEND(...) do {                                  \
	int n = snprintf(buffer + used, size - used, __VA_ARGS__); \
	if (n < 0 || (size_t)n >= size - used) {          \
		return -1;                                \
	}                                                 \
	used += n;                                        \
} while (0)

int es_json(char *buffer, size_t size, const struct es_message *m, bool historical)
{
	size_t used = 0;
	const float *values = NULL;
	unsigned int count = 0;

	if (m->kind == ACK) {
		/* Retrying a command must yield the exact original application ACK. */
		return es_ack_json(buffer, size, &m->ack);
	}
	APPEND("{\"seq\":%" PRIu32 ",\"uptime_ms\":%" PRId64 ",\"historical\":%s",
	       m->seq, m->uptime, historical ? "true" : "false");
	if (m->kind == STATUS) {
		APPEND(",\"online\":true,\"firmware_version\":\"" ES_VERSION "\""
		       ",\"queue_used\":%" PRIu32 ",\"dropped\":%" PRIu32, m->queued, m->dropped);
	} else {
		APPEND(",\"run_id\":%" PRIu32 ",\"cycle_id\":%" PRIu32, m->run, m->cycle);
	}
	if (m->kind == TELEMETRY) {
		APPEND(",\"led_on\":%s,\"led_activations\":%" PRIu32,
		       m->led < 0 ? "null" : (m->led ? "true" : "false"), m->led_activations);
		APPEND(",\"sec\":%" PRIu32 ",\"interval_ms\":%" PRIu32 ",\"means\":[",
		       m->sec, m->interval);
		values = m->means;
		count = ES_CHANNELS;
	} else if (m->kind == CYCLE) {
		APPEND(",\"complete\":%s,\"missing_count\":%d,\"missing_seconds\":[",
		       m->missing ? "false" : "true", __builtin_popcountll(m->missing));
		bool first = true;

		for (int i = 0; i < ES_SECONDS; i++) {
			if (m->missing & (UINT64_C(1) << i)) {
				APPEND("%s%d", first ? "" : ",", i);
				first = false;
			}
		}
		APPEND("]");
		if (!m->missing) {
			APPEND(",\"feature_version\":1,\"features\":[");
			values = m->features;
			count = ES_FEATURES;
		}
	}
	for (unsigned int i = 0; i < count; i++) {
		APPEND("%s%.9g", i ? "," : "", (double)values[i]);
	}
	APPEND("%s}", count ? "]" : "");
	return (int)used;
}
