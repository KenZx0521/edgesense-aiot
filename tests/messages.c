#include <assert.h>
#include <float.h>
#include <stdio.h>
#include "messages.h"

static void output(struct es_message *m, bool history)
{
	char json[ES_JSON_SIZE];

	assert(es_json(json, 8, m, history) < 0);
	assert(es_json(json, sizeof(json), m, history) > 0);
	puts(json);
}

int main(void)
{
	struct es_queue queue = {0};
	struct es_message m = {.kind = TELEMETRY, .run = 3, .cycle = 1, .sec = 4,
			       .interval = 5000, .means = {1, 2, 3, 4, 5, 6}};

	for (int i = 0; i < 56; i++) {
		es_enqueue(&queue, &m);
	}
	assert(queue.count == 56 && !queue.dropped);
	queue.pending = true;
	es_enqueue(&queue, &m);
	assert(queue.count == 56 && queue.dropped == 1);
	assert(queue.items[0].seq == 1 && queue.items[1].seq == 3);
	output(&queue.items[0], true);
	m = (struct es_message){.kind = CYCLE, .missing = (1ULL << 24) | (1ULL << 59)};
	for (int i = 0; i < 8; i++) {
		es_enqueue(&queue, &m);
	}
	assert(queue.count == 64 && queue.dropped == 1);
	output(&m, false);
	m.missing = 0;
	for (int i = 0; i < ES_FEATURES; i++) {
		m.features[i] = -FLT_MAX;
	}
	es_enqueue(&queue, &m);
	assert(queue.count == 64 && queue.dropped == 2);
	output(&m, false);
	es_acked(&queue);
	assert(queue.count == 63 && queue.items[0].seq == 4 && !queue.pending);
	m = (struct es_message){.kind = STATUS, .queued = queue.count, .dropped = queue.dropped};
	output(&m, false);
	return 0;
}
