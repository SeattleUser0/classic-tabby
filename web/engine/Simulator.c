/* SPDX-License-Identifier: GPL-3.0-only WITH GPL-3.0-linking-exception */
/* Browser platform adapter: in-memory display, storage and MIDI input.
 *
 * Classic Tabby revision log (the upstream file had no header)
 *   v0.4  2026-11-13  Task 17: fm1_midi_send_port takes several short messages in one call (the router's batch).
 *   v0.3  2026-11-12  Task 16: sim_test_flash_hook / _ops / _unguarded (flash guard test).
 *   v0.2  2026-11-10  Task 15 Step 4: fm1_control_request counts its calls
 *                     (sim_test_control_requests), for the A2 host tests; sim_test_request_passes(1)
 *                     makes sim_render run a control pass after a block that asked for one, as
 *                     the SDK does on the device (off by default: passes every 10 ms only).
 *   v0.1  2026-11-10  Task 13 Step 1: test hooks for the pass budget (host tests and the wasm
 *                     simulator): sim_test_costs (ticks one LCD band submit and one pass "take",
 *                     added to the diag clock app/diag.c ct_test_ticks_extra), and an event log
 *                     (sim_test_log: 'P' a control pass begins, 'M' a MIDI send, 'B' a band).
 *                     sim_test_pass runs one control pass without audio; sim_test_inject queues a
 *                     song note while a band paints. All off by default.
 */
#include "fm_patch.h"
#include "internal.h"
#include "fm1_engine_control.h"
#include "song_storage.h"
#include "clip_v3.h"
#include "song.h"
#include "audio_output.h"
#include "fm1_audio_io.h"
#include "smk37_controls.h"
#include <string.h>
#include <stdlib.h>

#ifdef __wasm__
#define EXPORT(name) __attribute__((export_name(name)))
#else
#define EXPORT(name)
#endif

enum { FLASH_BYTES = GROOVE_FLASH_BYTES, MIDI_QUEUE = 64, STATE_BYTES = 225 };
static struct fm1_controls controls;
static unsigned smk37_mode;
static uint16_t pixels[240 * 240];
static uint8_t leds[41], flash[FLASH_BYTES], state[STATE_BYTES];
static uint8_t file_buffer[GROOVE_PROJECT_TUNED_BYTES];
static uint32_t now_ms, frame_revision, frame_dirty, flash_revision;
static uint64_t frames;
static unsigned gate, midi_read, midi_write, midi_reset;
static uint8_t radio_features, radio_role;
static struct { uint8_t data[3], count; } midi[MIDI_QUEUE];
static int32_t previous[FM1_BLOCK_WORDS];
/* Task 13: the pass-budget test hooks (all zero / off unless a test sets them). */
extern uint32_t ct_test_ticks_extra;   /* app/diag.c (diag.h would rename the flash calls here) */
static uint32_t test_band_ticks, test_pass_ticks;
static int test_inject_band = -1; static unsigned test_bands_seen;   /* see sim_test_inject */
static char test_log[512]; static unsigned test_log_at;
static void test_event(char c) { if (test_log_at < sizeof test_log - 1) { test_log[test_log_at++] = c; test_log[test_log_at] = 0; } }
static float output[FM1_BLOCK_WORDS];
extern void groove_screen_snapshot(uint8_t state[8]);
extern int groove_screen_open(unsigned target);
extern int groove_screen_preset(unsigned slot);
extern unsigned groove_screen_preset_position(void);

void fm1_web_pause(void) { ++gate; }
void fm1_web_resume(void) { if (gate) --gate; }
void fm1_engine_stats_read(struct fm1_engine_stats *stats)
{
    if (!stats) return;
    memset(stats, 0, sizeof *stats);
    stats->submitted = stats->completed = (uint32_t)(frames / FM1_BLOCK_FRAMES);
}
uint32_t sim_test_control_requests;   /* v0.2: the A2 host tests read and clear it */
void fm1_control_request(void) { ++sim_test_control_requests; }
static unsigned test_request_passes;  /* v0.2: see sim_test_request_passes */
void fm1_audio_stats_read(struct fm1_audio_stats *stats)
{
    if (!stats) return;
    memset(stats, 0, sizeof *stats);
    stats->blocks = (uint32_t)(frames / FM1_BLOCK_FRAMES);
}
uint32_t fm1_millis(void) { return now_ms; }
void fm1_controls_init(void) {}
void fm1_controls_read(struct fm1_controls *value)
{
    if(smk37_mode) {
        smk37_controls_snapshot(value);
        value->keys|=controls.keys;value->buttons|=controls.buttons;
        for(unsigned i=0;i<7;++i)value->encoders[i]+=controls.encoders[i];
        value->battery=controls.battery;
    } else *value = controls;
    memset(controls.encoders, 0, sizeof controls.encoders);
}
void fm1_led_set(unsigned key, int on) { if (key < sizeof leds) leds[key] = on != 0; }
/* Track 16-row bands until the browser consumes the next display update. */
static void screen_changed(unsigned y, unsigned h)
{
    if (!h) return;
    unsigned first = y / 16, bands = (y + h - 1) / 16 - first + 1;
    frame_dirty |= ((1U << bands) - 1U) << first;
    ++frame_revision;
}
void fm1_screen_init(void) { memset(pixels, 0, sizeof pixels); screen_changed(0, 240); }
void fm1_screen_fill(unsigned x, unsigned y, unsigned w, unsigned h, uint16_t color)
{
    if (x > 240 || y > 240 || w > 240 - x || h > 240 - y) return;
    for (unsigned r = 0; r < h; ++r)
        for (unsigned c = 0; c < w; ++c) pixels[(y + r) * 240 + x + c] = color;
    if (w) screen_changed(y, h);
}
int fm1_screen_blit(unsigned x, unsigned y, unsigned w, unsigned h,
                    const uint16_t *source, size_t count)
{
    if (!source || x > 240 || y > 240 || w > 240 - x || h > 240 - y || count < w * h) return -1;
    for (unsigned r = 0; r < h; ++r)
        memcpy(pixels + (y + r) * 240 + x, source + r * w, w * 2);
    if (w) screen_changed(y, h);
    return 0;
}
/* Browser pixel copies complete immediately. */
int fm1_screen_pending(void) { return 0; }
int fm1_screen_submit(unsigned x, unsigned y, unsigned w, unsigned h,
                      uint16_t *source, size_t count)
{
    if (!w || !h || w > 240U || h > 240U || w * h > FM1_SCREEN_DMA_PIXELS) return -1;
    test_event('B'); ct_test_ticks_extra += test_band_ticks;   /* Task 13 */
    if (test_inject_band >= 0 && test_bands_seen++ == (unsigned)test_inject_band)
        groove_midi_song_note(0, 60, 100);   /* as the audio thread would, while the band paints */
    int result = fm1_screen_blit(x, y, w, h, source, count);
    if (!result)
        for (unsigned i = 0; i < w * h; ++i)
            source[i] = (uint16_t)((source[i] << 8) | (source[i] >> 8));
    return result;
}
/* Settings work in the preview; discovery and links require the real radio. */
int fm1_bluetooth_configure(unsigned features)
{
    if (features & ~(FM1_BT_AUDIO | FM1_BT_MIDI)) return -1;
    radio_features = (uint8_t)features;
    return 0;
}
void fm1_bluetooth_get_status(struct fm1_bluetooth_status *value)
{
    if (!value) return;
    memset(value, 0, sizeof *value);
    value->features = radio_features;
}
int fm1_ble_set_role(enum fm1_ble_role role)
{
    if (role != FM1_BLE_PERIPHERAL && role != FM1_BLE_CENTRAL) return -1;
    radio_role = (uint8_t)role;
    return 0;
}
int fm1_ble_scan(void) { return -3; }
int fm1_ble_connect(unsigned index) { (void)index; return -3; }
int fm1_ble_disconnect(void) { return -3; }
int fm1_ble_forget_bonds(void) { return -3; }
void fm1_ble_get_status(struct fm1_ble_status *value)
{
    if (!value) return;
    memset(value, 0, sizeof *value);
    value->role = radio_role;
}
int fm1_ble_get_device(unsigned index, struct fm1_ble_device *value)
{ (void)index; if (value) memset(value, 0, sizeof *value); return -1; }
uint32_t fm1_flash_size(void) { return sizeof flash; }
int fm1_flash_read(uint32_t at, void *data, size_t bytes)
{
    if (!data || at > sizeof flash || bytes > sizeof flash - at) return FM1_FLASH_INVALID;
    memcpy(data, flash + at, bytes); return 0;
}
/* Task 16 hang fix: the audio interrupt keeps running during a flash erase or write on the device, and
 * must not call into flash-resident SDK code then. The host tests set sim_test_flash_hook (called inside
 * every erase and write, as the audio interrupt would be) and read the count of operations that began
 * without ct_flash_busy set. */
extern volatile uint8_t ct_flash_busy;
uint32_t sim_test_flash_unguarded, sim_test_flash_ops;
void (*sim_test_flash_hook)(void);
static void flash_op_begin(void)
{
    ++sim_test_flash_ops;
    if (!ct_flash_busy) ++sim_test_flash_unguarded;
    if (sim_test_flash_hook) { void (*h)(void) = sim_test_flash_hook; sim_test_flash_hook = 0; h(); sim_test_flash_hook = h; }
}
int fm1_flash_write(uint32_t at, const void *data, size_t bytes)
{
    flash_op_begin();
    if (!data || at > sizeof flash || bytes > sizeof flash - at) return FM1_FLASH_INVALID;
    const uint8_t *source = data;
    for (size_t i = 0; i < bytes; ++i)
        if ((flash[at + i] & source[i]) != source[i]) return FM1_FLASH_NEEDS_ERASE;
    memcpy(flash + at, data, bytes); ++flash_revision; return 0;
}
int fm1_flash_erase(uint32_t at)
{
    flash_op_begin();
    if (at % FM1_FLASH_SECTOR_BYTES || at > sizeof flash - FM1_FLASH_SECTOR_BYTES) return FM1_FLASH_INVALID;
    memset(flash + at, 255, FM1_FLASH_SECTOR_BYTES); ++flash_revision; return 0;
}
const uint8_t *fm1_flash_map(uint32_t at, size_t bytes)
{ return at <= sizeof flash && bytes <= sizeof flash - at ? flash + at : NULL; }
int fm1_flash_invalidate(uint32_t at, size_t bytes)
{ return at <= sizeof flash && bytes <= sizeof flash - at ? 0 : FM1_FLASH_INVALID; }
/* Optional test capture; the ordinary offline workbench has no live outputs. */
enum { CAPTURE = 128 };   /* v0.4: was 64; one drain now hands a port its messages in one call, all or nothing */
static struct { uint8_t port, bytes, data[128]; } midi_capture[CAPTURE];
static unsigned capture_read, capture_write, capture_on, midi_ready = 7, midi_busy;
static unsigned midi_source = FM1_MIDI_USB;
unsigned fm1_midi_output_ports(void) { return 7; }
unsigned fm1_midi_input_ports(void) { return 6; }
unsigned fm1_midi_ready_ports(void) { return midi_ready; }
unsigned fm1_midi_input_source(void) { return midi_source; }
int fm1_midi_send_port(unsigned port, const uint8_t *data, size_t bytes)
{
    if (port >= 3 || !(midi_ready & (1U << port)) || !data || !bytes || bytes > 128) return -1;
    if ((midi_busy & (1U << port)) || (capture_on && capture_write - capture_read == CAPTURE)) return -2;
    /* v0.4 (Task 17): the device's port is a byte stream, and the router hands over several short messages in one
     * call. The capture keeps one entry per message, so a call that is not one SysEx is split at its status bytes. */
    if (data[0] != 0xf0 && data[0] >= 0x80 && bytes > (data[0] >= 0xf8 ? 1U : (data[0] & 0xe0U) == 0xc0U ? 2U : 3U)) {
        unsigned count = 0;
        for (size_t at = 0; at < bytes;) { unsigned s = data[at], len = s >= 0xf8 ? 1U : (s & 0xe0U) == 0xc0U ? 2U : 3U; if (s < 0x80 || at + len > bytes) return -1; at += len; ++count; }
        (void)count;
        test_event('M');
        for (size_t at = 0; at < bytes;) {
            unsigned s = data[at], len = s >= 0xf8 ? 1U : (s & 0xe0U) == 0xc0U ? 2U : 3U;
            if (capture_on && capture_write - capture_read == CAPTURE) return -2;   /* the capture is full: as for one message (the tests' capture is 128 messages; the device's ring is 256 bytes) */
            if (capture_on) { unsigned w = capture_write++ & (CAPTURE - 1U); midi_capture[w].port = (uint8_t)port; midi_capture[w].bytes = (uint8_t)len; memcpy(midi_capture[w].data, data + at, len); }
            at += len;
        }
        return 0;
    }
    test_event('M');   /* Task 13 */
    if (capture_on) {
        unsigned at = capture_write++ & (CAPTURE - 1U);
        midi_capture[at].port = (uint8_t)port; midi_capture[at].bytes = (uint8_t)bytes;
        memcpy(midi_capture[at].data, data, bytes);
    }
    return 0;
}
int fm1_midi_send(const uint8_t *data, size_t bytes)
{
    for (unsigned p = 0; p < 3; ++p) if (midi_ready & (1U << p)) {
        int r = fm1_midi_send_port(p, data, bytes); if (r) return r;
    }
    return 0;
}
EXPORT("sim_midi_capture") void sim_midi_capture(unsigned enable)
{ capture_on = enable != 0; capture_read = capture_write = 0; }
EXPORT("sim_midi_ports") void sim_midi_ports(unsigned ready, unsigned busy)
{ midi_ready = ready & 7; midi_busy = busy & 7; }
/* Encoded result: port in bits 8..9, byte count in bits 0..7; data in sim_file. */
EXPORT("sim_midi_output") unsigned sim_midi_output(void)
{
    if (capture_read == capture_write) return 0;
    unsigned at = capture_read++ & (CAPTURE - 1U), n = midi_capture[at].bytes;
    memcpy(file_buffer, midi_capture[at].data, n);
    return n | (unsigned)midi_capture[at].port << 8;
}
EXPORT("sim_midi_setting") unsigned sim_midi_setting(unsigned track, unsigned parameter)
{ return track < 8 ? groove_midi_setting(track, parameter) : 0; }
EXPORT("sim_midi_edit") void sim_midi_edit(unsigned track, unsigned parameter, int delta)
{ groove_settings_midi(track, parameter, delta); }

int fm1_midi_post(const uint8_t *data, size_t bytes)
{
    if (!data || !bytes || bytes > 3 || data[0] < 128) return -1;
    unsigned status = data[0], count = 0;
    if (status < 0xf0) count = (status & 0xe0) == 0xc0 ? 2 : 3;
    else if (status == 0xf1 || status == 0xf3) count = 2;
    else if (status == 0xf2) count = 3;
    else if (bytes == 3 && (status == 0xf8 || (status >= 0xfa && status <= 0xfc))) count = 3; /* decoded BLE timestamp */
    else if (status == 0xf6 || status == 0xf8 || status == 0xfa || status == 0xfb ||
             status == 0xfc || status == 0xfe || status == 0xff) count = 1;
    if (bytes != count) return -1;
    for (size_t i = 1; i < bytes; ++i) if (data[i] >= 128) return -1;
    unsigned next = (midi_write + 1) % MIDI_QUEUE;
    if (next == midi_read) { midi_read = midi_write; midi_reset = 1; return -1; }
    memcpy(midi[midi_write].data, data, bytes); midi[midi_write].count = (uint8_t)bytes;
    midi_write = next; return 0;
}
static void send(const uint8_t *data, unsigned bytes)
{ fm1_web_midi(data, bytes); }
EXPORT("sim_boot") void sim_boot(unsigned clear)
{
    /* Bit 0 clears storage; bit 1 previews the device startup animation. */
    if (clear & 1U) {
        /* Task 03 a: no factory sample bank; the region boots erased (song storage). */
        memset(flash, 255, sizeof flash);
        ++flash_revision;
    }
    smk37_mode=0;
    memset(&controls, 0, sizeof controls); controls.battery = 900; controls.knob = 1023;
    memset(leds, 0, sizeof leds); memset(previous, 0, sizeof previous);
    capture_read = capture_write = capture_on = midi_busy = 0; midi_ready = 7; midi_source = FM1_MIDI_USB;
    now_ms = 0; frames = 0; gate = midi_read = midi_write = midi_reset = 0;
    fm1_output_reset();
    radio_features = FM1_BT_AUDIO | FM1_BT_MIDI;
    radio_role = FM1_BLE_PERIPHERAL;
    fm1_web_init();
    if (!(clear & 2U)) groove_screen_open(0);
    fm1_web_control();
    /* Task 03 a: finish the song-region scan so the state is known after boot. */
    while (song_storage_state() == SONG_STORAGE_SCANNING) groove_samples_poll();
}
/* Task 03 a: song storage region state for tests and the workbench. */
EXPORT("sim_song_storage_state") unsigned sim_song_storage_state(void)
{ return song_storage_state() | (song_storage_old_sectors() << 8); }
EXPORT("sim_song_storage_initialize") int sim_song_storage_initialize(void)
{
    int r = song_storage_initialize();
    while (!r && song_storage_state() == SONG_STORAGE_ERASING) groove_samples_poll();
    return r;
}
/* Task 03 d: song storage and playback for tests and the workbench simulator. Records
 * and payloads pass through file_buffer (4264 bytes, enough for a 4096-byte image). */
EXPORT("sim_song_record_read") int sim_song_record_read(unsigned song)
{
    memset(file_buffer, 0xff, SONG_RECORD_BYTES);
    return song_record_read(song, (struct song_record *)file_buffer);
}
EXPORT("sim_song_record_write") int sim_song_record_write(unsigned song)
{ return song_record_write(song, (const struct song_record *)file_buffer); }
EXPORT("sim_song_record_delete") int sim_song_record_delete(unsigned song) { return song_record_delete(song); }
/* Task 05 (9.12): sim_block_write stores a v1 payload (format 0, as the tests of the old
 * format need), sim_block_write2 takes the format; sim_block_read returns the payload as
 * the device's kind-6 download does: always format 1 (a stored v1 block is upgraded). */
EXPORT("sim_block_write") int sim_block_write(unsigned song, unsigned id, unsigned bytes)
{ return song_block_append(song, id, SONG_FORMAT_V1, file_buffer, bytes); }
EXPORT("sim_block_write2") int sim_block_write2(unsigned song, unsigned id, unsigned format, unsigned bytes)
{ return song_block_append(song, id, format, file_buffer, bytes); }
EXPORT("sim_block_read") int sim_block_read(unsigned song, unsigned id)
{
    unsigned bytes = 0, format = SONG_FORMAT_V2;
    int r = song_block_read(song, id, file_buffer, &bytes, &format);
    if (!r && format == SONG_FORMAT_V1) bytes = song_payload_upgrade(file_buffer, bytes);
    return r ? (r > 0 ? -1 : r - 100) : (int)bytes;
}
/* Task 05: the project's sequencer settings (0 = swing) for the swing tests. */
EXPORT("sim_sequence_setting_edit") void sim_sequence_setting_edit(unsigned setting, int delta)
{ groove_sequence_setting_edit(setting, delta); }
/* Task 05: with the switch on, the MIDI lanes drain every block (the timing tests measure
 * the sequencer, not the 10 ms control poll below); off by default, as the device's
 * control loop is modelled by the 10 ms poll. */
static unsigned midi_drain_every_block;
EXPORT("sim_midi_drain") void sim_midi_drain(unsigned on) { midi_drain_every_block = on != 0; }
unsigned song_test_position(unsigned *remainder);
EXPORT("sim_song_units") unsigned sim_song_units(void) { return song_test_position(NULL); }   /* Task 05 timing tests */
/* Task 03 e: a batch stream (transfer kind 7, up to SONG_BATCH_BYTES) has its own buffer;
 * file_buffer is too small. The result is song_block_batch()'s (0, or negative). */
static uint8_t batch_buffer[SONG_BATCH_BYTES];
EXPORT("sim_batch_buffer") uint8_t *sim_batch_buffer(void) { return batch_buffer; }
EXPORT("sim_block_batch") int sim_block_batch(unsigned song, unsigned bytes)
{ return bytes <= sizeof batch_buffer ? song_block_batch(song, batch_buffer, bytes) : SONG_INVALID; }
EXPORT("sim_song_free") uint32_t sim_song_free(void)
{ uint32_t f = 0, r = 0; (void)song_storage_status(&f, &r); return f; }
EXPORT("sim_song_reclaimable") uint32_t sim_song_reclaimable(void)
{ uint32_t f = 0, r = 0; (void)song_storage_status(&f, &r); return r; }
EXPORT("sim_song_compact") int sim_song_compact(void)
{
    int r = song_storage_compact();
    while (!r && song_storage_state() == SONG_STORAGE_COMPACTING) groove_samples_poll();
    return r;
}
EXPORT("sim_song_load") int sim_song_load(unsigned song) { return song_load(song); }
/* tabby-v1.8: the pad settings (app/pad_feel.c): which 0..3 changed by delta, returns the value; and a peak's velocity */
#include "../../app/pad_feel.h"
EXPORT("sim_pad_feel") unsigned sim_pad_feel(unsigned which, int delta) { (void)pad_feel_edit(which, delta); return pad_feel_get(which); }
EXPORT("sim_pad_velocity") unsigned sim_pad_velocity(unsigned peak) { return pad_feel_velocity(peak); }
EXPORT("sim_pad_level") unsigned sim_pad_level(void) { return smk37_pad_level | (uint32_t)smk37_pad_slow << 16; }
EXPORT("sim_song_play") int sim_song_play(void) { return song_play(); }
/* tabby-v1.2: as remote command 29 {1, song} does on the device: load and show the song */
extern void ct_screen_song_select(unsigned song);
EXPORT("sim_song_select") int sim_song_select(unsigned song) { int r = song_load(song); ct_screen_song_select(song); return r; }
EXPORT("sim_song_stop") void sim_song_stop(void) { song_stop(); }
EXPORT("sim_song_jump") int sim_song_jump(unsigned row) { return song_queue_jump(row); }
EXPORT("sim_song_send_setup") int sim_song_send_setup(void) { return song_send_setup(); } /* Task 04 */
/* Task 06 (9.13): per-track queues (kind 0 launch `row`, 1 stop, 2 back to song, 3 all back
 * to song) and the per-track status word: state | row << 8 | queued << 16. */
EXPORT("sim_song_track") int sim_song_track(unsigned kind, unsigned track, unsigned row)
{
    if (kind == 0) return song_track_launch(track, row);
    if (kind == 1) return song_track_stop(track);
    if (kind == 2) return song_track_attach(track);
    if (kind == 3) { song_track_attach_all(); return 0; }
    if (kind == 4) return song_clip_launch(track, row);   /* Task 17 Goal 4: by clip place */
    if (kind == 5) return song_track_unqueue(track);
    return -1;
}
/* Task 06 (c): the colour a pad shows now (smk37_pad_color: the TRACK LAUNCH page's view
 * when that page is open, otherwise the stock view with `lit` = 0). */
EXPORT("sim_pad_color") uint32_t sim_pad_color(unsigned pad) { return pad < 16 ? smk37_pad_color(pad, 0) : 0; }
/* Task 17 Goal 4: the CLIPS / SCENES page state (ct_screen_clips_read) into the file buffer; returns its length. */
EXPORT("sim_mix_toggle") void sim_mix_toggle(unsigned track, unsigned solo) { groove_mix_toggle(track, solo); }   /* tests: the mixer's mute, as the MIX page sets it */
/* Goal 6: the STEP page state (ct_screen_steps_read) into the file buffer; the editor by number: 1 save, 2 discard,
 * 3 open the page on (track, place); the edited clip (its v3 payload) into the file buffer, returns its length. */
EXPORT("sim_steps_state") unsigned sim_steps_state(void) { return ct_screen_steps_read(file_buffer); }
EXPORT("sim_edit") int sim_edit(unsigned op, unsigned track, unsigned place)
{ if (op == 1) return song_edit_save(); if (op == 2) { song_edit_discard(); return 0; } if (op == 3) return ct_screen_steps_open(track, place); if (op == 4) return ct_screen_setup_do(); return -1; }
EXPORT("sim_setup_state") unsigned sim_setup_state(void) { return ct_screen_setup_read(file_buffer); }   /* tabby-v04.10: the CLIP SETTING page */
EXPORT("sim_edit_clip") unsigned sim_edit_clip(void)
{ const uint8_t *c = song_edit_clip(); if (!c) return 0; unsigned n = clip_v3_bytes(c); memcpy(file_buffer, c, n); return n; }
EXPORT("sim_clips_state") unsigned sim_clips_state(void) { return ct_screen_clips_read(file_buffer); }
EXPORT("sim_song_track_status") uint32_t sim_song_track_status(unsigned track)
{
    struct song_status st; song_status_read(&st);
    if (track >= 8) return 0;
    return st.track_state[track] | (uint32_t)st.track_row[track] << 8 | (uint32_t)st.track_queued[track] << 16;
}
/* song | playing << 8 | row << 16 | step << 24; the second word: repeat | next << 8 |
 * queued << 16 | error << 24; underruns in the third. */
/* tabby-v1.2: the screen copy's remote command as the device answers it (app/screen.c ct_screen_shot), for
 * tools/linux/screens.mjs and tests/workbench/screen-copy.mjs: the reply's bytes are at sim_shot_buffer(). */
extern int ct_screen_shot(unsigned what, unsigned offset, uint8_t *out);
static uint8_t shot_reply[64];
EXPORT("sim_shot") int sim_shot(unsigned what, unsigned offset) { return ct_screen_shot(what, offset, shot_reply); }
EXPORT("sim_heap_free") uint32_t sim_heap_free(void) { return ct_heap_free(); }   /* tabby-v1.7.3 */
int groove_settings_export(uint8_t *out); int groove_settings_import(const uint8_t *in, unsigned bytes);
EXPORT("sim_settings_export") int sim_settings_export(void) { return groove_settings_export(file_buffer) ? -1 : 44; }   /* kind 8 (tabby-v1.8: version 2, 44 bytes: CT_SETTINGS_BYTES of app/diag.h) */
EXPORT("sim_settings_import") int sim_settings_import(unsigned bytes) { return groove_settings_import(file_buffer, bytes ? bytes : 44); }   /* the length read (40: version 1) */
EXPORT("sim_source_state") uint32_t sim_source_state(void) { return ct_screen_source_state(); }
size_t sim_engine_bytes(unsigned type);
EXPORT("sim_engine_size") uint32_t sim_engine_size(unsigned type) { return (uint32_t)sim_engine_bytes(type); }
extern size_t sim_engine_limit;
EXPORT("sim_engine_limit_set") void sim_engine_limit_set(uint32_t bytes) { sim_engine_limit = bytes; }   /* tabby-v1.7.3: 0 = none */
EXPORT("sim_track_source") unsigned sim_track_source(unsigned t) { return ct_track_source(t); }
EXPORT("sim_track_source_set") int sim_track_source_set(unsigned t, unsigned source) { return ct_track_source_set(t, source); }
EXPORT("sim_shot_buffer") const uint8_t *sim_shot_buffer(void) { return shot_reply; }
/* the device's own track levels, given to the simulator before its pictures are compared (tools/linux/screens.mjs --match) */
EXPORT("sim_track_level") unsigned sim_track_level(unsigned t, unsigned level)
{
    struct groove_view v;
    for (unsigned n = 0; n < 130; ++n) { groove_get_view(t, 0, &v); if (v.volume == level) break; groove_control_edit(t, 0, level > v.volume ? 1 : -1, 0); }
    return v.volume;
}
/* ... and a track whose sound was edited on the device (EDIT on HOME): one step of the tone control and back */
/* tabby-v1.4: the tests written before the launch grace queue their launches on the bar line itself */
void song_test_launch_grace(unsigned blocks);
EXPORT("sim_launch_grace") void sim_launch_grace(unsigned blocks) { song_test_launch_grace(blocks); }
EXPORT("sim_track_edited") unsigned sim_track_edited(unsigned t)
{
    /* tabby-v1.7.3: set the flag itself; nudging a control up and back returned 0 where the control stood at its end
     * (tabby-v1.7.2-rc5: "the simulator could not mark track 1 as edited") */
    struct groove_view v; void sim_track_modified_set(unsigned t);
    sim_track_modified_set(t);
    groove_get_view(t, 0, &v); return v.modified;
}
EXPORT("sim_song_status") uint32_t sim_song_status(unsigned word)
{
    struct song_status st; song_status_read(&st);
    if (word == 1) return st.repeat | (uint32_t)st.next_row << 8 | (uint32_t)st.queued << 16 | (uint32_t)st.error << 24;
    if (word == 2) return st.underruns | (uint32_t)st.late << 16;   /* Task 04: late count in the high half */
    if (word == 3) return st.events;
    if (word == 4) return st.bar | (uint32_t)st.bar_step << 16 | (uint32_t)st.song_over << 24;   /* Task 06: the master clock */
    if (word == 5) return st.follow;   /* Task 16: external clock follow state (song.h) */
    return st.song | (uint32_t)st.playing << 8 | (uint32_t)st.row << 16 | (uint32_t)st.step << 24;
}
EXPORT("sim_control") void sim_control(unsigned kind, unsigned index, int value)
{
    if (kind == 0 && index < 14) {
        if (value) controls.buttons |= 1U << index; else controls.buttons &= ~(1U << index);
    } else if (kind == 1 && index < 27) {
        if (value) controls.keys |= 1U << index; else controls.keys &= ~(1U << index);
    } else if (kind == 2 && index < 7 && value >= -127 && value <= 127)
        controls.encoders[index] = (int16_t)value;
    else if (kind == 3 && index == 0 && value >= 0 && value <= 1023) {
        controls.knob = (uint16_t)value;smk37_master_set((unsigned)value);
    }
    else return;
    fm1_web_control();
}
EXPORT("sim_release") void sim_release(void)
{
    if(smk37_mode)smk37_controls_release();
    controls.keys = controls.buttons = 0;
    memset(controls.encoders, 0, sizeof controls.encoders); fm1_web_control();
}
EXPORT("sim_smk37") int sim_smk37(unsigned kind,unsigned id,int value)
{
    if(kind>SMK37_FADER || id>=37 || value < -127 || value>127)return -1;
    if(kind!=SMK37_ENCODER && value<0)return -1;
    smk37_mode=1;smk37_control_event(kind,id,value);fm1_web_control();return 0;
}
EXPORT("sim_smk37_state") unsigned sim_smk37_state(void)
{ return smk37_fader_bank()|(smk37_pad_steps()<<1)|(smk37_mode<<2)|(smk37_shift()<<3)|
    (smk37_pickup_mask()<<8)|(smk37_master_level()<<16); }
EXPORT("sim_smk37_session") unsigned sim_smk37_session(unsigned track)
{ return groove_track_role(track)|(groove_midi_input_channel(track)<<8); }
EXPORT("sim_smk37_instruments") unsigned sim_smk37_instruments(void)
{
    unsigned key=smk37_performance_track(0),pad=smk37_performance_track(1);
    return key|(pad<<3)|(groove_midi_input_channel(key)<<6)|(groove_midi_input_channel(pad)<<10)|
        ((smk37_performance_octave(0)+2)<<14)|((smk37_performance_octave(1)+2)<<17)|
        (smk37_pad_focus()<<20)|(smk37_pad_aftertouch()<<21);
}
EXPORT("sim_smk37_pad_labels") const char *sim_smk37_pad_labels(void)
{
    static char labels[16][8];
    static const char *const names[12]={"C","C#","D","D#","E","F","F#","G","G#","A","A#","B"};
    unsigned track=smk37_performance_track(1),count=groove_pad_count(track);
    memset(labels,0,sizeof labels);
    for(unsigned i=0;i<16;++i) {
        if(count) {
            const char *name=i<count?groove_pad_label(track,i):"--";
            unsigned length=(unsigned)strlen(name);if(length>7)length=7;
            memcpy(labels[i],name,length);
        } else {
            unsigned note=48+i+12*smk37_performance_octave(1);
            const char *name=names[note%12];unsigned length=(unsigned)strlen(name);
            memcpy(labels[i],name,length);labels[i][length]=(char)('0'+note/12-1);
        }
    }
    return &labels[0][0];
}
EXPORT("sim_smk37_pad_notes") unsigned sim_smk37_pad_notes(void)
{
    if(smk37_pad_steps() || smk37_shift())return 0;
    unsigned notes=0,count=groove_pad_count(smk37_performance_track(1));
    for(unsigned i=0;i<(count?count:16);++i)
        if(smk37_screen_pad_key(i)>=27)notes|=1U<<i;
    return notes;
}
EXPORT("sim_clear") void sim_clear(void)
{
    /* Clear project slots and their staging sector, not the song region.
     * Keep the monitor setting when restarting the browser instruments. */
    unsigned level = smk37_mode?smk37_master_level():controls.knob;
    memset(flash, 255, GROOVE_SAMPLE_OFFSET); ++flash_revision;
    sim_boot(0);
    sim_control(3, 0, (int)level);
}
EXPORT("sim_panic") void sim_panic(void)
{
    sim_release(); midi_read = midi_write = midi_reset = 0;
    const uint8_t reset = 255; send(&reset, 1); memset(previous, 0, sizeof previous);
}
static void tap(unsigned button) { sim_control(0, button, 1); sim_control(0, button, 0); }
EXPORT("sim_tap_tempo") void sim_tap_tempo(void)
{
    groove_screen_tap(fm1_millis());
}
EXPORT("sim_open") int sim_open(unsigned target)
{
    sim_release();
    int result = groove_screen_open(target);
    fm1_web_control();
    return result;
}
EXPORT("sim_preset") int sim_preset(unsigned slot)
{
    /* The panel loader retires Normal keys and retains live Play pitches. */
    int result = groove_screen_preset(slot);
    fm1_web_control();
    return result;
}
extern const char *groove_screen_web_knobs(void);
extern unsigned groove_screen_web_first(void);
extern int groove_screen_web_step(unsigned step, unsigned toggle);
extern const void *groove_screen_web_targets(void);
extern unsigned groove_screen_web_target_count(void), groove_screen_web_context(void), groove_screen_web_mask(void);
extern int groove_screen_web_adjust(unsigned context, unsigned action, unsigned index, unsigned owner, int delta);
extern void groove_screen_web_fine(unsigned fine);
EXPORT("sim_lcd_targets") const void *sim_lcd_targets(void) { return groove_screen_web_targets(); }
EXPORT("sim_lcd_count") unsigned sim_lcd_count(void) { return groove_screen_web_target_count(); }
EXPORT("sim_lcd_context") unsigned sim_lcd_context(void) { return groove_screen_web_context(); }
EXPORT("sim_lcd_mask") unsigned sim_lcd_mask(void) { return groove_screen_web_mask(); }
EXPORT("sim_lcd") int sim_lcd(unsigned context, unsigned action, unsigned index, unsigned owner, int delta)
{
    int result = groove_screen_web_adjust(context, action, index, owner, delta);
    if (result < 0) return result;
    groove_screen_web_fine(1);
    if (result) sim_control(2, (unsigned)result - 1, delta);
    else fm1_web_control();
    groove_screen_web_fine(0);
    return 0;
}
EXPORT("sim_knobs") const char *sim_knobs(void) { return groove_screen_web_knobs(); }
EXPORT("sim_step_first") unsigned sim_step_first(void) { return groove_screen_web_first(); }
EXPORT("sim_step") int sim_step(unsigned step, unsigned toggle)
{
    sim_release();
    int result = groove_screen_web_step(step, toggle);
    fm1_web_control(); return result;
}
EXPORT("sim_project_name") const char *sim_project_name(void)
{
    static char name[13]; groove_project_name(name); return name;
}
EXPORT("sim_preset_position") unsigned sim_preset_position(void) { return groove_screen_preset_position(); }
EXPORT("sim_project_dirty") unsigned sim_project_dirty(void) { return groove_project_dirty(); }
EXPORT("sim_edit_revision") uint32_t sim_edit_revision(void) { return groove_edit_revision(); }
EXPORT("sim_project_revision") uint32_t sim_project_revision(void) { return groove_project_revision(); }
EXPORT("sim_count_in") unsigned sim_count_in(void) { return groove_sequence_count_in(); }
EXPORT("sim_select") int sim_select(unsigned track, unsigned source)
{
    if (track >= GROOVE_TRACKS || source > GROOVE_SOURCES) return -1;
    uint8_t view[8]; groove_screen_snapshot(view);
    /* Keep FX visible when selecting another track from the web selector. */
    if (source == GROOVE_SOURCES && view[1] == 10U) {
        sim_release(); sim_control(2, 0, (int)track - view[0]); return 0;
    }
    sim_open(0); groove_screen_snapshot(view);
    sim_control(2, 0, (int)track - view[0]);
    if (source < GROOVE_SOURCES) {
        int delta = (int)source - (int)groove_source_type(track);
        if (delta) sim_control(2, 3, delta);
        if (delta) tap(9);
        if (groove_source_type(track) != source) return -1;
    }
    return 0;
}
EXPORT("sim_block_frames") unsigned sim_block_frames(void) { return FM1_BLOCK_FRAMES; }
/* Read-only acceptance state; note 255 means the arpeggiator gate is closed. */
extern unsigned groove_arp_test_note(unsigned track);
EXPORT("sim_arp") unsigned sim_arp(unsigned track)
{
    return groove_arp_test_note(track) | (groove_arp_enabled(track) << 8) |
           (groove_arp_setting(track, 0) << 9) | (groove_arp_setting(track, 1) << 11) |
           (groove_arp_setting(track, 2) << 13) | (groove_arp_setting(track, 3) << 15) |
           (groove_arp_setting(track, 4) << 17) | (groove_arp_setting(track, 5) << 23);
}
EXPORT("sim_render") const float *sim_render(void)
{
    /* Preserve one block of output latency. */
    for (unsigned i = 0; i < FM1_BLOCK_WORDS; ++i) output[i] = (float)previous[i] * (1.0f / 8388608.0f);
    if (midi_reset) { const uint8_t reset = 255; send(&reset, 1); midi_reset = 0; }
    while (midi_read != midi_write) {
        send(midi[midi_read].data, midi[midi_read].count); midi_read = (midi_read + 1) % MIDI_QUEUE;
    }
    uint32_t asked = sim_test_control_requests;
    (void)fm1_engine_render(previous, FM1_BLOCK_FRAMES);
    /* v0.2: a pass request made by the audio block (option A2) gets its pass, when the test asks. */
    if (test_request_passes && sim_test_control_requests != asked) fm1_web_control();
    if (midi_drain_every_block) groove_midi_poll();   /* Task 05 test switch */
    fm1_output_mix(previous);
    frames += FM1_BLOCK_FRAMES; uint32_t next = (uint32_t)(frames * 1000U / 44100U);
    unsigned poll = now_ms / 10U != next / 10U; now_ms = next;
    if (poll) { fm1_web_tick(); fm1_web_control(); }
    return output;
}
EXPORT("sim_state") const uint8_t *sim_state(void)
{
    groove_screen_snapshot(state);
    for (unsigned t = 0; t < GROOVE_TRACKS; ++t) {
        struct groove_view v; groove_get_view(t, state[2], &v); unsigned at = 8 + t * 20;
        state[at] = v.type; state[at + 1] = v.program; state[at + 2] = v.volume; state[at + 3] = v.level;
        state[at + 4] = v.muted; state[at + 5] = v.solo; state[at + 6] = v.playing; state[at + 7] = v.play_step;
        state[at + 8] = v.clock_mode; state[at + 9] = v.clock_state;
        state[at + 10] = (uint8_t)v.tempo; state[at + 11] = (uint8_t)(v.tempo >> 8);
        memcpy(state + at + 12, &v.active_steps, 8);
        state[209 + t] = v.sequence_length;
        state[217 + t] = v.next_length;
    }
    memcpy(state + 168, leds, sizeof leds); return state;
}
EXPORT("sim_pixels") const uint16_t *sim_pixels(void) { return pixels; }
EXPORT("sim_frame_revision") uint32_t sim_frame_revision(void) { return frame_revision; }
EXPORT("sim_frame_changes") unsigned sim_frame_changes(void)
{ unsigned dirty = frame_dirty; frame_dirty = 0; return dirty; }
EXPORT("sim_flash") uint8_t *sim_flash(void) { return flash; }
/* Classic Tabby Task 11: the simulated USER size (CT_USER_BYTES: 536576 stock, 471040 in the
 * probe layout), so Simulator.js and the tests never assume it. */
EXPORT("sim_flash_size") uint32_t sim_flash_size(void) { return sizeof flash; }
EXPORT("sim_flash_revision") uint32_t sim_flash_revision(void) { return flash_revision; }
EXPORT("sim_file") uint8_t *sim_file(void) { return file_buffer; }
/* Task 03 a: sim_sample_* and sim_library_* are gone with the sampler and the DX7 user
 * library. */
EXPORT("sim_export") int sim_export(void) { return groove_project_export(file_buffer, sizeof file_buffer); }
EXPORT("sim_import") int sim_import(unsigned bytes) { return groove_project_import(file_buffer, bytes); }
/* Task 03 f: sim_factory_name / sim_factory_project are gone with the factory scenes. */
EXPORT("sim_patch_export") int sim_patch_export(void)
{ uint8_t v[8]; groove_screen_snapshot(v); return groove_fm_copy(v[0], file_buffer, NULL); }
EXPORT("sim_patch_import") int sim_patch_import(void)
{ uint8_t v[8]; groove_screen_snapshot(v); return groove_fm_import(v[0], file_buffer); }
EXPORT("sim_timbre_export") int sim_timbre_export(void)
{ uint8_t v[8]; groove_screen_snapshot(v); return groove_timbre_export(v[0], file_buffer, sizeof file_buffer); }
EXPORT("sim_timbre_import") int sim_timbre_import(void)
{ uint8_t v[8]; groove_screen_snapshot(v); return groove_timbre_import(v[0], file_buffer, sizeof(struct groove_preset)); }
EXPORT("sim_library_load") int sim_library_load(unsigned track, unsigned program)
{
    uint8_t v[8]; groove_screen_snapshot(v);
    if (track != v[0] || program >= FM1_FM_PROGRAMS || groove_source_type(track) != GROOVE_DX7) return -1;
    struct groove_preset tone;
    int r = groove_timbre_export(track, (uint8_t *)&tone, sizeof tone);
    if (r) return r;
    tone.program = (uint8_t)program; tone.modified = 0;
    memset(&tone.controls, 0, sizeof tone.controls); tone.controls.envelope[2] = 100;
    groove_fm_program(tone.data, program);
    return groove_timbre_import(track, (uint8_t *)&tone, sizeof tone);
}
EXPORT("sim_midi_from") int sim_midi_from(unsigned source, unsigned bytes)
{
    if (source >= 3 || !bytes || bytes > 1024) return -1;
    if (bytes <= 3) {
        unsigned status = file_buffer[0], n = status < 0xf0 ? ((status & 0xe0) == 0xc0 ? 2 : 3)
            : status == 0xf1 || status == 0xf3 ? 2 : status == 0xf2 ? 3
            : status == 0xf6 || status == 0xf8 || status == 0xfa || status == 0xfb || status == 0xfc || status == 0xfe || status == 0xff ? 1 : 0;
        if (status < 128 || n != bytes) return -1;
        for (unsigned i = 1; i < bytes; ++i) if (file_buffer[i] >= 128) return -1;
        fm1_app_midi_received(source, file_buffer, bytes); return 0;
    }
    if (file_buffer[0] != 0xf0 || file_buffer[bytes - 1] != 0xf7) return -1;
    midi_source = source; fm1_app_sysex(file_buffer, bytes); midi_source = FM1_MIDI_USB;
    fm1_web_control(); return 0;
}
/* Task 13 Step 1: band = ticks (24 MHz) one LCD band submit takes; pass = ticks every control
 * pass takes right after the router flush (other work: the SDK, the audio thread's share). */
EXPORT("sim_test_costs") void sim_test_costs(uint32_t band, uint32_t pass)
{ test_band_ticks = band; test_pass_ticks = pass; }
/* Task 13: on the n-th band submit from now (0 = the next), queue a song note on track 1 into the
 * router's lane 0, as the audio thread's song tick does during a pass; -1 turns it off. */
EXPORT("sim_test_inject") void sim_test_inject(int band) { test_inject_band = band; test_bands_seen = 0; }
EXPORT("sim_test_log") const char *sim_test_log(void) { return test_log; }
EXPORT("sim_test_log_reset") void sim_test_log_reset(void) { test_log_at = 0; test_log[0] = 0; }
/* One control pass, as the SDK's 10 ms tick would run it, without rendering audio. */
EXPORT("sim_test_request_passes") void sim_test_request_passes(unsigned on) { test_request_passes = on; }
EXPORT("sim_test_pass") void sim_test_pass(void) { fm1_web_control(); }
uint32_t sim_test_pass_ticks(void) { return test_pass_ticks; }
void sim_test_pass_event(void) { test_event('P'); }
EXPORT("sim_midi") int sim_midi(unsigned bytes) { return sim_midi_from(FM1_MIDI_USB, bytes); }

/* The browser has no hardware streams; the same APP mixer still runs. */
int fm1_usb_audio_read(int32_t *pcm, unsigned frames, uint16_t gains[2])
{
    if (!pcm || !gains || frames != FM1_BLOCK_FRAMES) return -1;
    gains[0] = gains[1] = 0;
    return 0;
}
int fm1_bluetooth_audio_read(int16_t *pcm, unsigned frames)
{ return pcm && frames == FM1_BLOCK_FRAMES ? 0 : -1; }
int fm1_usb_audio_write(const int32_t *pcm, unsigned frames)
{ return pcm && frames == FM1_BLOCK_FRAMES ? 0 : -1; }
