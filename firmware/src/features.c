#include <math.h>
#include "features.h"

/* UART v1 order: PS1, PS2, EPS1, FS1, TS1, VS1. */
static const uint8_t rates[ES_CHANNELS] = {100, 100, 100, 10, 1, 1};

void es_accumulate(struct es_stats *stats, uint8_t sec, const float values[ES_VALUES])
{
	for (int i = 0; i < ES_CHANNELS; i++) {
		struct es_channel *s = &stats->channels[i];
		double sum = 0;

		for (int j = 0; j < rates[i]; j++) {
			float x = *values++;

			if (!s->count || x < s->min) {
				s->min = x;
			}
			if (!s->count || x > s->max) {
				s->max = x;
			}
			/* Welford's update, retaining precision until the float32 output. */
			double value = x;
			double delta = value - s->mean;

			s->count++;
			s->mean += delta / s->count;
			s->m2 += delta * (value - s->mean);
			sum += value;
		}
		stats->seconds[sec][i] = sum / rates[i];
	}
}

void es_features(const struct es_stats *stats, float out[ES_FEATURES])
{
	for (int i = 0; i < ES_CHANNELS; i++) {
		const struct es_channel *s = &stats->channels[i];

		out[4 * i] = s->mean;
		out[4 * i + 1] = sqrt(s->m2 / s->count);
		out[4 * i + 2] = s->min;
		out[4 * i + 3] = s->max;
	}
}
