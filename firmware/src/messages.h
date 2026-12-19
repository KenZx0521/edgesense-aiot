#ifndef EDGESENSE_MESSAGES_H
#define EDGESENSE_MESSAGES_H

#include "commands.h"

#define ES_CAPACITY 64
#define ES_JSON_SIZE 1024

enum es_kind { TELEMETRY, CYCLE, STATUS, ACK };

struct es_message {
	enum es_kind kind;
	uint32_t seq, run, cycle;
	int64_t uptime;
	union {
		struct es_ack ack;
		struct {
			uint32_t sec, interval;
			int led;
			uint32_t led_activations;
			float means[ES_CHANNELS];
		};
		struct {
			uint64_t missing;
			float features[ES_FEATURES];
		};
		struct {
			uint32_t queued, dropped;
		};
	};
};

struct es_queue {
	struct es_message items[ES_CAPACITY];
	uint32_t count, dropped, sequence;
	bool pending;
};

void es_enqueue(struct es_queue *q, struct es_message *m);
void es_acked(struct es_queue *q);
int es_json(char *buffer, size_t size, const struct es_message *m, bool historical);

#endif
