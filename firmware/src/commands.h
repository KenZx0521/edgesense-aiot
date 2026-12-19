#ifndef EDGESENSE_COMMANDS_H
#define EDGESENSE_COMMANDS_H

#include "uart_v1.h"

#define ES_NORMAL_INTERVAL_MS 5000
#define ES_BOOST_INTERVAL_MS 1000
#define ES_BOOST_DURATION_S 30
#define ES_COMMAND_TTL_MS 10000
#define ES_COMMAND_ID_MAX 64

struct es_ack {
	char cmd_id[ES_COMMAND_ID_MAX + 1];
	uint32_t run_id, interval_ms;
	int64_t uptime_ms;
	enum { ES_ACK_REJECTED, ES_ACK_APPLIED, ES_ACK_RESTORED } status;
};

/* Zero-initialize. Serialize updates and use the same monotonic clock for
 * UART completion, command receipt and the reporting interval.
 */
struct es_commands {
	uint32_t run, cycle;
	bool complete;
	int64_t ended_ms, restore_ms;
	uint32_t applied_cycle;
	struct es_ack original;
};

enum es_decision {
	ES_INVALID,   /* Malformed payload, no trustworthy reply. */
	ES_REJECTED,
	ES_APPLIED,   /* Only this result starts a boost. */
	ES_REPLAY,    /* Return the original applied ACK without side effects. */
};

void es_command_run(struct es_commands *s, uint32_t run);
void es_command_cycle(struct es_commands *s, const struct es_cycle *cycle, int64_t now);
uint32_t es_command_interval(const struct es_commands *s, int64_t now);
enum es_decision es_command_receive(struct es_commands *s, const char *json, size_t len,
				    int64_t now, struct es_ack *ack);
int es_ack_json(char *buffer, size_t size, const struct es_ack *ack);

#endif
