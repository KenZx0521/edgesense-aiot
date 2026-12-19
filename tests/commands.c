#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "commands.h"

int main(int argc, char **argv)
{
	assert(argc == 2);
	int64_t now = strtoll(argv[1], NULL, 10);
	struct es_commands state = {0};
	struct es_cycle cycle = {.run = 7, .cycle = 412, .complete = true, .unique = ES_SECONDS};
	struct es_ack ack;
	char request[1024], reply[192];
	size_t len = fread(request, 1, sizeof(request), stdin);

	es_command_run(&state, 7);
	es_command_cycle(&state, &cycle, 60000);
	enum es_decision result = es_command_receive(&state, request, len, now, &ack);

	if (result != ES_APPLIED) {
		assert(state.original.status != ES_ACK_APPLIED && !state.restore_ms);
		assert(es_command_interval(&state, now) == 5000);
		if (result == ES_INVALID) {
			return 0;
		}
		assert(result == ES_REJECTED && ack.status == ES_ACK_REJECTED);
	} else {
		assert(ack.status == ES_ACK_APPLIED && state.restore_ms == now + 30000);
		assert(es_command_interval(&state, now + 29999) == 1000);
		assert(es_command_interval(&state, now + 30000) == 5000);
	}
	assert(es_ack_json(reply, 8, &ack) < 0);
	assert(es_ack_json(reply, sizeof(reply), &ack) > 0);
	puts(reply);
	return 0;
}
