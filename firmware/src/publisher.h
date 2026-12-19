#ifndef EDGESENSE_PUBLISHER_H
#define EDGESENSE_PUBLISHER_H

#include "uart_v1.h"

void es_network_info(uint8_t info[6]);
void es_tick(void);
void es_publish_frame(const struct es_frame *frame, const float means[ES_CHANNELS]);
void es_publish_cycle(const struct es_cycle *cycle);

#endif
