#ifndef EDGESENSE_FEATURES_H
#define EDGESENSE_FEATURES_H

#include <stdint.h>

#define ES_CHANNELS 6
#define ES_SECONDS 60
#define ES_VALUES 312
#define ES_FEATURES (ES_CHANNELS * 4)

struct es_channel {
	double mean, m2;
	float min, max;
	uint16_t count;
};

/* Start each cycle with a zero-initialized state. Retain means, not raw samples. */
struct es_stats {
	struct es_channel channels[ES_CHANNELS];
	float seconds[ES_SECONDS][ES_CHANNELS];
};

void es_accumulate(struct es_stats *stats, uint8_t sec, const float values[ES_VALUES]);
/* Call only after all 60 unique seconds. Each channel yields mean, population
 * standard deviation, minimum and maximum, in that order.
 */
void es_features(const struct es_stats *stats, float out[ES_FEATURES]);

#endif
