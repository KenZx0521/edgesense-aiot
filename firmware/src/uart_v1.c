#include <string.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/crc.h>
#include "uart_v1.h"

#define HEADER 16
#define PAYLOAD (ES_VALUES * sizeof(float))
#define BODY (HEADER + PAYLOAD)

_Static_assert(BODY + 4 == ES_SIZE, "UART v1 requires binary32");
_Static_assert(sizeof(ES_VERSION) == 17, "expected 16-character source version");

void es_init(struct es_parser *p, void (*on_frame)(const struct es_frame *),
	     void (*on_cycle)(const struct es_cycle *))
{
	memset(p, 0, sizeof(*p));
	p->on_frame = on_frame;
	p->on_cycle = on_cycle;
}

static enum es_error check_header(const uint8_t *b)
{
	if (b[2] != 1) {
		return ES_VERSION_ERROR;
	}
	if (b[3] >= ES_SECONDS) {
		return ES_SECOND;
	}
	if (sys_get_le16(b + 12) != PAYLOAD) {
		return ES_LENGTH;
	}
	if (sys_get_le16(b + 14) != 0) {
		return ES_RESERVED;
	}
	return ES_OK;
}

static enum es_error decode(const uint8_t *b, struct es_frame *f)
{
	uint32_t crc = sys_get_le32(b + BODY);

	if (crc32_ieee(b, BODY) != crc) {
		return ES_CRC;
	}
	f->run = sys_get_le32(b + 4);
	f->cycle = sys_get_le32(b + 8);
	f->sec = b[3];
	f->crc = crc;
	for (size_t i = 0; i < ES_VALUES; i++) {
		uint32_t bits = sys_get_le32(b + HEADER + 4 * i);

		if ((bits & 0x7f800000) == 0x7f800000) {
			return ES_NONFINITE;
		}
		memcpy(&f->values[i], &bits, sizeof(bits));
	}
	return ES_OK;
}

static void close_cycle(struct es_parser *p)
{
	if (p->current.unique && !p->current.complete && p->on_cycle) {
		p->on_cycle(&p->current);
	}
	p->current = (struct es_cycle){0};
	memset(&p->stats, 0, sizeof(p->stats));
	memset(p->checksums, 0, sizeof(p->checksums));
}

void es_finish(struct es_parser *p)
{
	close_cycle(p);
	p->used = 0;
}

static void accept(struct es_parser *p)
{
	const struct es_frame *f = &p->frame;
	struct es_cycle *c = &p->current;
	uint64_t bit = UINT64_C(1) << f->sec;

	if (!c->unique || c->run != f->run || c->cycle != f->cycle) {
		close_cycle(p);
		c->run = f->run;
		c->cycle = f->cycle;
		c->missing = (UINT64_C(1) << ES_SECONDS) - 1;
	}
	if (!(c->missing & bit)) {
		if (p->checksums[f->sec] == f->crc) {
			p->duplicates++;
		} else {
			p->rejected[ES_CONFLICT]++;
		}
		return;
	}
	p->checksums[f->sec] = f->crc;
	c->missing &= ~bit;
	c->unique++;
	es_accumulate(&p->stats, f->sec, f->values);
	c->complete = !c->missing;
	if (c->complete) {
		es_features(&p->stats, c->features);
	}
	if (p->on_frame) {
		p->on_frame(f);
	}
	/* Retain the seen mask until the boundary to suppress late duplicates. */
	if (c->complete && p->on_cycle) {
		p->on_cycle(c);
	}
}

/* Keep a possible next header, including an E at the end of a short read. */
static void resync(struct es_parser *p)
{
	size_t i = 1;

	while (i < p->used) {
		if (p->buffer[i] == 'E' && (i + 1 == p->used || p->buffer[i + 1] == 'S')) {
			break;
		}
		i++;
	}
	p->used -= i;
	memmove(p->buffer, p->buffer + i, p->used);
}

void es_feed(struct es_parser *p, const uint8_t *bytes, size_t len)
{
	while (len) {
		if (p->used < 2) {
			uint8_t byte = *bytes++;

			len--;
			if (byte == 'E') {
				p->buffer[0] = byte;
				p->used = 1;
			} else if (p->used && byte == 'S') {
				p->buffer[1] = byte;
				p->used = 2;
			} else {
				p->used = 0;
			}
			continue;
		}
		size_t room = (p->used < HEADER ? HEADER : ES_SIZE) - p->used;
		size_t n = room < len ? room : len;

		memcpy(p->buffer + p->used, bytes, n);
		p->used += n;
		bytes += n;
		len -= n;
		while (p->used >= HEADER) {
			enum es_error error = check_header(p->buffer);

			if (!error && p->used < ES_SIZE) {
				break;
			}
			if (!error) {
				error = decode(p->buffer, &p->frame);
			}
			if (!error) {
				accept(p);
				p->used = 0;
				break;
			}
			p->rejected[error]++;
			resync(p);
		}
	}
}

/* Diagnostic reply on TX only. Reconstruct from decoded fields, never echo RX. */
void es_receipt(const struct es_frame *f, uint8_t *out)
{
	memcpy(out, "ER" ES_VERSION, 18);
	uint8_t *b = out + 18;

	memcpy(b, "ES\x01", 3);
	b[3] = f->sec;
	sys_put_le32(f->run, b + 4);
	sys_put_le32(f->cycle, b + 8);
	sys_put_le16(PAYLOAD, b + 12);
	sys_put_le16(0, b + 14);
	for (size_t i = 0; i < ES_VALUES; i++) {
		uint32_t bits;

		memcpy(&bits, &f->values[i], sizeof(bits));
		sys_put_le32(bits, b + HEADER + 4 * i);
	}
	sys_put_le32(f->crc, b + BODY);
}
