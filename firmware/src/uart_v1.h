#ifndef EDGESENSE_UART_V1_H
#define EDGESENSE_UART_V1_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "features.h"

#define ES_SIZE 1268
#define ES_RECEIPT_SIZE (2 + 16 + ES_SIZE)

struct es_frame {
	uint32_t run, cycle, crc;
	uint8_t sec;
	float values[ES_VALUES];
};

enum es_error {
	ES_OK,
	ES_VERSION_ERROR,
	ES_SECOND,
	ES_LENGTH,
	ES_RESERVED,
	ES_CRC,
	ES_NONFINITE,
	ES_CONFLICT,
	ES_ERRORS
};

struct es_cycle {
	uint32_t run, cycle;
	uint64_t missing;
	uint8_t unique;
	bool complete;
	float features[ES_FEATURES]; /* Valid only when complete. */
};

struct es_parser {
	uint8_t buffer[ES_SIZE];
	size_t used;
	struct es_frame frame;
	struct es_cycle current;
	struct es_stats stats;
	uint32_t checksums[ES_SECONDS];
	uint32_t rejected[ES_ERRORS], duplicates;
	void (*on_frame)(const struct es_frame *);
	void (*on_cycle)(const struct es_cycle *);
};

/* Callbacks run synchronously. Their arguments are valid only during the call.
 * A complete cycle is reported on its 60th unique frame. Incomplete cycles
 * report diagnostics only, on a change of run/cycle or es_finish().
 */
void es_init(struct es_parser *p, void (*on_frame)(const struct es_frame *),
	     void (*on_cycle)(const struct es_cycle *));
void es_feed(struct es_parser *p, const uint8_t *bytes, size_t len);
void es_finish(struct es_parser *p);
void es_receipt(const struct es_frame *frame, uint8_t *out);

#endif
