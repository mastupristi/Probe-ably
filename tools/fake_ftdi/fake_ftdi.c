// SPDX-License-Identifier: CERN-OHL-S-2.0
//
// Fake FT2232H for OpenOCD 0.12.0, loaded with LD_PRELOAD in place of the
// libusb calls made by src/jtag/drivers/mpsse.c. No hardware is touched.
//
// It answers the device enumeration that mpsse.c expects (VID/PID 0403:6010,
// bcdDevice 0x0700 = FT2232H, two bulk endpoints per interface), decodes the
// MPSSE command stream (FTDI AN_108) and writes one log line per event:
//
//   control <request> <value> <index>     vendor control transfer (reset, bitmode...)
//   gpio <out> <dir>                       channel A GPIO after a 0x80 or 0x82 command,
//                                          16 bits, high byte = ACBUS
//   shift <bits> <flags>                   clocked transfer; flags: 1 = data out on DO
//                                          (ADBUS1), 2 = data in on DI (ADBUS2),
//                                          4 = TMS out (ADBUS3)
//   unknown <opcode>                       command the decoder does not know
//
// Every read returns FAKE_FTDI_READ_BYTE (default 0xff) for data bits, i.e. a
// target that never answers. Log file: FAKE_FTDI_LOG (default stderr).
//
// EEPROM reads (vendor request 0x90, used by libftdi/ftdi_eeprom) return the
// words of the file FAKE_FTDI_EEPROM, little-endian; 0xffff past its end (a blank
// 93C56) or when the variable is not set.

#include <libusb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FAKE_VID 0x0403
#define FAKE_PID 0x6010
#define FAKE_BCD_DEVICE 0x0700 /* FT2232H, mpsse.c open_matching_device() */
#define PACKET_SIZE 512
#define STATUS_BYTES 2
#define MAX_PENDING_READ (1 << 20)
#define MAX_QUEUE 64
#define SIO_READ_EEPROM_REQUEST 0x90
#define EEPROM_MAX_BYTES 512 /* 93C66 */

static int fake_ctx_storage, fake_dev_storage, fake_handle_storage;
#define FAKE_CTX ((libusb_context *)&fake_ctx_storage)
#define FAKE_DEV ((libusb_device *)&fake_dev_storage)
#define FAKE_HANDLE ((libusb_device_handle *)&fake_handle_storage)

static FILE *log_file;
static uint16_t gpio_out, gpio_dir;
static uint8_t read_byte = 0xff;
static unsigned char pending[MAX_PENDING_READ];
static size_t pending_len;
static struct libusb_transfer *queue[MAX_QUEUE];
static int queue_len;
static unsigned char eeprom[EEPROM_MAX_BYTES];
static size_t eeprom_len;
static int eeprom_loaded;

static void eeprom_load(void)
{
	if (eeprom_loaded)
		return;
	eeprom_loaded = 1;
	memset(eeprom, 0xff, sizeof(eeprom));
	const char *path = getenv("FAKE_FTDI_EEPROM");
	FILE *f = path ? fopen(path, "rb") : NULL;
	if (f) {
		eeprom_len = fread(eeprom, 1, sizeof(eeprom), f);
		fclose(f);
	}
}

static void log_open(void)
{
	if (log_file)
		return;
	const char *path = getenv("FAKE_FTDI_LOG");
	log_file = path ? fopen(path, "w") : NULL;
	if (!log_file)
		log_file = stderr;
	const char *byte = getenv("FAKE_FTDI_READ_BYTE");
	if (byte)
		read_byte = (uint8_t)strtoul(byte, NULL, 0);
}

static void log_line(const char *fmt, unsigned a, unsigned b, unsigned c)
{
	log_open();
	fprintf(log_file, fmt, a, b, c);
	fputc('\n', log_file);
	fflush(log_file);
}

static void expect_read(size_t bytes)
{
	if (pending_len + bytes > MAX_PENDING_READ) {
		log_line("error read-overflow %u %u %u", (unsigned)bytes, 0, 0);
		return;
	}
	memset(pending + pending_len, read_byte, bytes);
	pending_len += bytes;
}

static void set_gpio(int high_byte, uint8_t value, uint8_t direction)
{
	int shift = high_byte ? 8 : 0;
	gpio_out = (uint16_t)((gpio_out & ~(0xff << shift)) | (value << shift));
	gpio_dir = (uint16_t)((gpio_dir & ~(0xff << shift)) | (direction << shift));
	log_line("gpio 0x%04x 0x%04x", gpio_out, gpio_dir, 0);
}

/* Number of argument bytes of the non-shift MPSSE commands (AN_108 section 3). */
static int fixed_arguments(uint8_t op)
{
	switch (op) {
	case 0x84: case 0x85: case 0x87: case 0x88: case 0x89:
	case 0x8a: case 0x8b: case 0x8c: case 0x8d: case 0x96: case 0x97:
		return 0;
	case 0x8e:
		return 1;
	case 0x86: case 0x8f: case 0x9c: case 0x9d: case 0x9e:
		return 2;
	default:
		return -1;
	}
}

/* Decode one data-shifting command (opcode < 0x80); returns bytes consumed after the opcode. */
static int shift_command(uint8_t op, const unsigned char *arg, int left)
{
	int write = op & 0x10, read = op & 0x20, tms = op & 0x40, bit_mode = op & 0x02;
	if (tms || bit_mode) {
		int need = (tms || write) ? 2 : 1;
		if (left < need)
			return -1;
		unsigned flags = (tms ? 4u : (write ? 1u : 0u)) | (read ? 2u : 0u);
		log_line("shift %u %u %u", arg[0] + 1u, flags, 0);
		if (read)
			expect_read(1);
		return need;
	}
	if (left < 2)
		return -1;
	unsigned bytes = (arg[0] | (arg[1] << 8)) + 1u;
	if (write && left < 2 + (int)bytes)
		return -1;
	log_line("shift %u %u %u", bytes * 8, (write ? 1u : 0u) | (read ? 2u : 0u), 0);
	if (read)
		expect_read(bytes);
	return 2 + (write ? (int)bytes : 0);
}

static void decode_mpsse(const unsigned char *buf, int len)
{
	int i = 0;
	while (i < len) {
		uint8_t op = buf[i++];
		int used;
		if (op == 0x80 || op == 0x82) {
			used = 2;
			if (i + used <= len)
				set_gpio(op == 0x82, buf[i], buf[i + 1]);
		} else if (op == 0x81 || op == 0x83) {
			used = 0;
			expect_read(1);
		} else if (op < 0x80) {
			used = shift_command(op, buf + i, len - i);
		} else {
			used = fixed_arguments(op);
			if (used < 0) {
				log_line("unknown 0x%02x %u %u", op, 0, 0);
				return;
			}
		}
		if (used < 0 || i + used > len) {
			log_line("error truncated-command 0x%02x %u %u", op, 0, 0);
			return;
		}
		i += used;
	}
}

static void complete(struct libusb_transfer *t)
{
	if (t->status == LIBUSB_TRANSFER_CANCELLED) {
		t->actual_length = 0;
	} else if (!(t->endpoint & 0x80)) {
		t->actual_length = t->length;
		t->status = LIBUSB_TRANSFER_COMPLETED;
	} else {
		int n = 0;
		do {
			if (n + STATUS_BYTES > t->length)
				break;
			t->buffer[n++] = 0x32; /* modem status */
			t->buffer[n++] = 0x60; /* line status */
			size_t chunk = PACKET_SIZE - STATUS_BYTES;
			if (chunk > pending_len)
				chunk = pending_len;
			if (n + (int)chunk > t->length)
				chunk = (size_t)(t->length - n);
			memcpy(t->buffer + n, pending, chunk);
			memmove(pending, pending + chunk, pending_len - chunk);
			pending_len -= chunk;
			n += (int)chunk;
		} while (pending_len > 0);
		t->actual_length = n;
		t->status = LIBUSB_TRANSFER_COMPLETED;
	}
	t->callback(t);
}

/* --- libusb API used by mpsse.c --------------------------------------------- */

int LIBUSB_CALL libusb_init(libusb_context **ctx)
{
	log_open();
	if (ctx)
		*ctx = FAKE_CTX;
	return LIBUSB_SUCCESS;
}

void LIBUSB_CALL libusb_exit(libusb_context *ctx)
{
	(void)ctx;
	log_line("exit %u %u %u", 0, 0, 0);
}

ssize_t LIBUSB_CALL libusb_get_device_list(libusb_context *ctx, libusb_device ***list)
{
	static libusb_device *devices[2] = { FAKE_DEV, NULL };
	(void)ctx;
	*list = devices;
	return 1;
}

void LIBUSB_CALL libusb_free_device_list(libusb_device **list, int unref)
{
	(void)list;
	(void)unref;
}

int LIBUSB_CALL libusb_get_device_descriptor(libusb_device *dev, struct libusb_device_descriptor *desc)
{
	(void)dev;
	memset(desc, 0, sizeof(*desc));
	desc->bLength = LIBUSB_DT_DEVICE_SIZE;
	desc->bDescriptorType = LIBUSB_DT_DEVICE;
	desc->bcdUSB = 0x0200;
	desc->idVendor = FAKE_VID;
	desc->idProduct = FAKE_PID;
	desc->bcdDevice = FAKE_BCD_DEVICE;
	desc->iManufacturer = 1;
	desc->iProduct = 2;
	desc->iSerialNumber = 3;
	desc->bNumConfigurations = 1;
	return LIBUSB_SUCCESS;
}

int LIBUSB_CALL libusb_open(libusb_device *dev, libusb_device_handle **handle)
{
	(void)dev;
	*handle = FAKE_HANDLE;
	return LIBUSB_SUCCESS;
}

void LIBUSB_CALL libusb_close(libusb_device_handle *handle)
{
	(void)handle;
	log_line("close %u %u %u", 0, 0, 0);
}

libusb_device *LIBUSB_CALL libusb_get_device(libusb_device_handle *handle)
{
	(void)handle;
	return FAKE_DEV;
}

uint8_t LIBUSB_CALL libusb_get_bus_number(libusb_device *dev)
{
	(void)dev;
	return 1;
}

int LIBUSB_CALL libusb_get_port_numbers(libusb_device *dev, uint8_t *ports, int len)
{
	(void)dev;
	if (len < 1)
		return LIBUSB_ERROR_OVERFLOW;
	ports[0] = 1;
	return 1;
}

int LIBUSB_CALL libusb_get_string_descriptor_ascii(libusb_device_handle *handle, uint8_t index,
	unsigned char *data, int length)
{
	static const char *const strings[] = { "", "FTDI", "Probe-ably fake FT2232H", "FAKE0001" };
	(void)handle;
	const char *s = index < 4 ? strings[index] : "";
	int n = snprintf((char *)data, (size_t)length, "%s", s);
	return n < length ? n : length - 1;
}

int LIBUSB_CALL libusb_get_config_descriptor(libusb_device *dev, uint8_t index,
	struct libusb_config_descriptor **config)
{
	static struct libusb_endpoint_descriptor endpoints[2][2];
	static struct libusb_interface_descriptor altsettings[2];
	static struct libusb_interface interfaces[2];
	static struct libusb_config_descriptor descriptor;
	(void)dev;
	(void)index;
	for (int i = 0; i < 2; i++) {
		endpoints[i][0].bEndpointAddress = (uint8_t)(0x81 + 2 * i); /* IN */
		endpoints[i][0].wMaxPacketSize = PACKET_SIZE;
		endpoints[i][1].bEndpointAddress = (uint8_t)(0x02 + 2 * i); /* OUT */
		endpoints[i][1].wMaxPacketSize = PACKET_SIZE;
		altsettings[i].bInterfaceNumber = (uint8_t)i;
		altsettings[i].bNumEndpoints = 2;
		altsettings[i].endpoint = endpoints[i];
		interfaces[i].altsetting = &altsettings[i];
		interfaces[i].num_altsetting = 1;
	}
	descriptor.bNumInterfaces = 2;
	descriptor.bConfigurationValue = 1;
	descriptor.interface = interfaces;
	*config = &descriptor;
	return LIBUSB_SUCCESS;
}

void LIBUSB_CALL libusb_free_config_descriptor(struct libusb_config_descriptor *config)
{
	(void)config;
}

int LIBUSB_CALL libusb_get_configuration(libusb_device_handle *handle, int *config)
{
	(void)handle;
	*config = 1;
	return LIBUSB_SUCCESS;
}

int LIBUSB_CALL libusb_set_configuration(libusb_device_handle *handle, int config)
{
	(void)handle;
	(void)config;
	return LIBUSB_SUCCESS;
}

int LIBUSB_CALL libusb_detach_kernel_driver(libusb_device_handle *handle, int interface_number)
{
	(void)handle;
	(void)interface_number;
	return LIBUSB_ERROR_NOT_FOUND;
}

int LIBUSB_CALL libusb_claim_interface(libusb_device_handle *handle, int interface_number)
{
	(void)handle;
	log_line("claim %u %u %u", (unsigned)interface_number, 0, 0);
	return LIBUSB_SUCCESS;
}

int LIBUSB_CALL libusb_release_interface(libusb_device_handle *handle, int interface_number)
{
	(void)handle;
	(void)interface_number;
	return LIBUSB_SUCCESS;
}

int LIBUSB_CALL libusb_control_transfer(libusb_device_handle *handle, uint8_t request_type,
	uint8_t request, uint16_t value, uint16_t index, unsigned char *data, uint16_t length,
	unsigned int timeout)
{
	(void)handle;
	(void)request_type;
	(void)timeout;
	log_line("control %u 0x%04x %u", request, value, index);
	if (request == SIO_READ_EEPROM_REQUEST && data && length >= 2) {
		eeprom_load();
		size_t at = (size_t)index * 2;
		data[0] = at + 1 < EEPROM_MAX_BYTES ? eeprom[at] : 0xff;
		data[1] = at + 1 < EEPROM_MAX_BYTES ? eeprom[at + 1] : 0xff;
		return 2;
	}
	return length;
}

struct libusb_transfer *LIBUSB_CALL libusb_alloc_transfer(int iso_packets)
{
	size_t size = sizeof(struct libusb_transfer)
		+ (size_t)iso_packets * sizeof(struct libusb_iso_packet_descriptor);
	return calloc(1, size);
}

void LIBUSB_CALL libusb_free_transfer(struct libusb_transfer *transfer)
{
	free(transfer);
}

int LIBUSB_CALL libusb_submit_transfer(struct libusb_transfer *transfer)
{
	if (queue_len >= MAX_QUEUE)
		return LIBUSB_ERROR_BUSY;
	if (!(transfer->endpoint & 0x80))
		decode_mpsse(transfer->buffer, transfer->length);
	transfer->status = LIBUSB_TRANSFER_COMPLETED;
	queue[queue_len++] = transfer;
	return LIBUSB_SUCCESS;
}

int LIBUSB_CALL libusb_cancel_transfer(struct libusb_transfer *transfer)
{
	transfer->status = LIBUSB_TRANSFER_CANCELLED;
	return LIBUSB_SUCCESS;
}

int LIBUSB_CALL libusb_handle_events_timeout_completed(libusb_context *ctx, struct timeval *tv,
	int *completed)
{
	struct libusb_transfer *batch[MAX_QUEUE];
	int n = queue_len;
	(void)ctx;
	(void)tv;
	(void)completed;
	memcpy(batch, queue, (size_t)n * sizeof(batch[0]));
	queue_len = 0;
	for (int i = 0; i < n; i++)
		complete(batch[i]);
	return LIBUSB_SUCCESS;
}
