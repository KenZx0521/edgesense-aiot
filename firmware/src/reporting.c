#include <string.h>
#include "reporting.h"

/* A new run clears the deadline. Retain the previous command's identity
 * until GPIO confirms the LED is off, even across that boundary.
 */
static void restore(struct es_reports *s, int64_t now)
{
	if (s->pending_restore.status == ES_ACK_RESTORED &&
	    now >= s->commands.restore_ms && es_led_set(false)) {
		struct es_message m = {.kind = ACK, .ack = s->pending_restore};

		m.ack.uptime_ms = now;
		es_enqueue(&s->queue, &m);
		s->pending_restore = (struct es_ack){0};
	}
}

void es_report_frame(struct es_reports *s, const struct es_frame *frame,
		     const float means[ES_CHANNELS], int64_t now)
{
	struct es_message *latest = &s->latest;

	if (s->commands.run != frame->run) {
		es_command_run(&s->commands, frame->run);
		restore(s, now);
		s->last_report = now;
	}
	s->fresh = frame->run >= 3;
	if (s->fresh) {
		latest->kind = TELEMETRY;
		latest->run = frame->run;
		latest->cycle = frame->cycle;
		latest->sec = frame->sec;
		memcpy(latest->means, means, sizeof(latest->means));
	}
}

void es_report_cycle(struct es_reports *s, const struct es_cycle *cycle, int64_t now)
{
	struct es_message m = {
		.kind = CYCLE, .run = cycle->run, .cycle = cycle->cycle,
		.uptime = now, .missing = cycle->missing,
	};

	es_command_cycle(&s->commands, cycle, now);
	if (cycle->complete) {
		memcpy(m.features, cycle->features, sizeof(m.features));
	}
	es_enqueue(&s->queue, &m);
}

void es_report_command(struct es_reports *s, const char *json, size_t len, int64_t now)
{
	struct es_message m = {.kind = ACK};

	restore(s, now);
	struct es_commands next = s->commands;
	enum es_decision decision = es_command_receive(&next, json, len, now, &m.ack);

	if (decision == ES_INVALID) {
		return;
	}
	if (decision == ES_APPLIED) {
		if (s->pending_restore.status != ES_ACK_RESTORED && es_led_set(true)) {
			s->commands = next;
			s->pending_restore = m.ack;
			s->pending_restore.status = ES_ACK_RESTORED;
			s->pending_restore.interval_ms = ES_NORMAL_INTERVAL_MS;
			s->led_activations++;
		} else {
			es_led_set(false);
			m.ack.status = ES_ACK_REJECTED;
			m.ack.interval_ms = ES_NORMAL_INTERVAL_MS;
		}
	}
	es_enqueue(&s->queue, &m);
}

void es_report_tick(struct es_reports *s, int64_t now)
{
	restore(s, now);
	int64_t elapsed = now - s->last_report;

	if (s->fresh && elapsed >= es_command_interval(&s->commands, now)) {
		s->latest.uptime = now;
		s->latest.interval = elapsed;
		s->latest.led = es_led_read();
		s->latest.led_activations = s->led_activations;
		s->last_report = now;
		s->fresh = false;
		es_enqueue(&s->queue, &s->latest);
	}
	if (now - s->last_status >= 10000) {
		struct es_message status = {
			.kind = STATUS, .uptime = now, .queued = s->queue.count,
			.dropped = s->queue.dropped,
		};

		s->last_status = now;
		es_enqueue(&s->queue, &status);
	}
}
