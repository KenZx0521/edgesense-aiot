#ifndef EDGESENSE_REPORTING_H
#define EDGESENSE_REPORTING_H

#include "messages.h"

/* Serialize these operations with the outgoing queue. No socket I/O here. */
struct es_reports {
	struct es_commands commands;
	struct es_ack pending_restore;
	struct es_queue queue;
	struct es_message latest;
	int64_t last_report, last_status;
	uint32_t led_activations;
	bool fresh;
};

/* The board supplies the GPIO implementation. A negative read is unknown. */
bool es_led_set(bool on);
int es_led_read(void);

void es_report_frame(struct es_reports *s, const struct es_frame *frame,
		     const float means[ES_CHANNELS], int64_t now);
void es_report_cycle(struct es_reports *s, const struct es_cycle *cycle, int64_t now);
void es_report_command(struct es_reports *s, const char *json, size_t len, int64_t now);
void es_report_tick(struct es_reports *s, int64_t now);

#endif
