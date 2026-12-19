#include <inttypes.h>
#include <stdio.h>
#include <string.h>
#include "commands.h"

void es_command_run(struct es_commands *s, uint32_t run)
{
	if (s->run != run) {
		*s = (struct es_commands){.run = run};
	}
}

void es_command_cycle(struct es_commands *s, const struct es_cycle *cycle, int64_t now)
{
	/* UCI rows advance within a run. A repeated callback cannot renew TTL. */
	if (now < 0 || cycle->run != s->run || !cycle->complete || cycle->missing ||
	    cycle->unique != ES_SECONDS || (s->complete && cycle->cycle <= s->cycle)) {
		return;
	}
	s->complete = true;
	s->cycle = cycle->cycle;
	s->ended_ms = now;
}

uint32_t es_command_interval(const struct es_commands *s, int64_t now)
{
	bool active = now >= s->original.uptime_ms && now < s->restore_ms;

	return active ? ES_BOOST_INTERVAL_MS : ES_NORMAL_INTERVAL_MS;
}

/* The cmd topic has a closed, flat schema. Consume the entire length-delimited
 * payload, rejecting duplicate keys, unknown fields and integer overflow.
 */
struct input {
	const char *p, *end;
};

static void space(struct input *in)
{
	while (in->p < in->end && (*in->p == ' ' || *in->p == '\t' ||
				   *in->p == '\r' || *in->p == '\n')) {
		in->p++;
	}
}

static bool take(struct input *in, char ch)
{
	space(in);
	if (in->p == in->end || *in->p != ch) {
		return false;
	}
	in->p++;
	return true;
}

/* Names and IDs are unescaped printable ASCII. Never truncate a cmd_id. */
static bool token(struct input *in, char *out, size_t size)
{
	if (!take(in, '"')) {
		return false;
	}
	while (in->p < in->end && *in->p != '"') {
		char c = *in->p++;

		if (c < '!' || c > '~' || c == '\\' || size <= 1) {
			return false;
		}
		*out++ = c;
		size--;
	}
	*out = '\0';
	return take(in, '"');
}

static bool number(struct input *in, uint32_t *out)
{
	space(in);
	const char *start = in->p;
	uint32_t value = 0;

	while (in->p < in->end && *in->p >= '0' && *in->p <= '9') {
		unsigned int digit = *in->p++ - '0';

		if (value > (UINT32_MAX - digit) / 10) {
			return false;
		}
		value = value * 10 + digit;
	}
	*out = value;
	return in->p > start && (in->p - start == 1 || *start != '0');
}

struct command {
	char id[ES_COMMAND_ID_MAX + 1], action[16];
	uint32_t run, cycle, interval, duration, ttl;
};

static bool parse(struct input in, struct command *cmd)
{
	struct field {
		const char *key;
		uint32_t *integer;
		char *text;
		size_t size;
	} fields[] = {
		{.key = "cmd_id", .text = cmd->id, .size = sizeof(cmd->id)},
		{.key = "action", .text = cmd->action, .size = sizeof(cmd->action)},
		{.key = "run_id", .integer = &cmd->run},
		{.key = "cycle_id", .integer = &cmd->cycle},
		{.key = "interval_ms", .integer = &cmd->interval},
		{.key = "duration_s", .integer = &cmd->duration},
		{.key = "ttl_ms", .integer = &cmd->ttl},
	};
	const size_t count = sizeof(fields) / sizeof(fields[0]);

	for (size_t i = 0; i < count; i++) {
		char key[16];
		size_t k = 0;

		if (!take(&in, i ? ',' : '{') || !token(&in, key, sizeof(key)) || !take(&in, ':')) {
			return false;
		}
		while (k < count && (!fields[k].key || strcmp(fields[k].key, key))) {
			k++;
		}
		if (k == count) {
			return false;
		}
		struct field *f = &fields[k];

		bool valid = f->integer ? number(&in, f->integer) : token(&in, f->text, f->size);

		if (!valid) {
			return false;
		}
		f->key = NULL; /* Each field must occur exactly once. */
	}
	if (!take(&in, '}')) {
		return false;
	}
	space(&in);
	return in.p == in.end && cmd->id[0] != '\0';
}

enum es_decision es_command_receive(struct es_commands *s, const char *json, size_t len,
				    int64_t now, struct es_ack *ack)
{
	struct command cmd = {0};

	if (!json || !parse((struct input){json, json + len}, &cmd)) {
		return ES_INVALID;
	}
	*ack = (struct es_ack){
		.run_id = cmd.run, .uptime_ms = now, .interval_ms = es_command_interval(s, now),
	};
	memcpy(ack->cmd_id, cmd.id, sizeof(ack->cmd_id));
	if (!s->complete || cmd.run != s->run || cmd.cycle != s->cycle || now < s->ended_ms ||
	    strcmp(cmd.action, "BOOST") || cmd.interval != ES_BOOST_INTERVAL_MS ||
	    cmd.duration != ES_BOOST_DURATION_S || cmd.ttl != ES_COMMAND_TTL_MS) {
		return ES_REJECTED;
	}

	/* A retry may arrive after expiry or restoration. Match the entire
	 * request before returning the saved ACK, never re-arm the timer.
	 */
	if (s->original.status == ES_ACK_APPLIED && !strcmp(cmd.id, s->original.cmd_id)) {
		if (cmd.cycle != s->applied_cycle) {
			return ES_REJECTED;
		}
		*ack = s->original;
		return ES_REPLAY;
	}
	if ((s->original.status == ES_ACK_APPLIED && cmd.cycle == s->applied_cycle) ||
	    now < s->restore_ms ||
	    now - s->ended_ms > ES_COMMAND_TTL_MS ||
	    now > INT64_MAX - ES_BOOST_DURATION_S * 1000) {
		return ES_REJECTED;
	}
	ack->status = ES_ACK_APPLIED;
	ack->interval_ms = ES_BOOST_INTERVAL_MS;
	s->original = *ack;
	s->applied_cycle = cmd.cycle;
	s->restore_ms = now + ES_BOOST_DURATION_S * 1000;
	return ES_APPLIED;
}

int es_ack_json(char *buffer, size_t size, const struct es_ack *ack)
{
	static const char *const status[] = {
		[ES_ACK_REJECTED] = "rejected",
		[ES_ACK_APPLIED] = "applied",
		[ES_ACK_RESTORED] = "restored",
	};
	int n = snprintf(buffer, size,
			 "{\"cmd_id\":\"%s\",\"run_id\":%" PRIu32 ",\"status\":\"%s\","
			 "\"interval_ms\":%" PRIu32 ",\"uptime_ms\":%" PRId64 "}",
			 ack->cmd_id, ack->run_id, status[ack->status],
			 ack->interval_ms, ack->uptime_ms);

	return n < 0 || (size_t)n >= size ? -1 : n;
}
