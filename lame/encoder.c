// The little that the song picker needs from LAME, the mp3 encoder. build.sh turns this and LAME into lame.wasm.
// The settings are the same ones build.py gives to ffmpeg: VBR quality 3, joint stereo, no bit reservoir, no tags except LAME's own header.
#include <stdlib.h>
#include "lame.h"

#define CHUNK 65536                      // samples per call
static float left[CHUNK], right[CHUNK];
static unsigned char out[CHUNK * 2 + 7200];
static lame_t lame;

__attribute__((export_name("left_at")))  float *left_at(void)  { return left; }
__attribute__((export_name("right_at"))) float *right_at(void) { return right; }
__attribute__((export_name("out_at")))   unsigned char *out_at(void) { return out; }
__attribute__((export_name("chunk")))    int chunk(void) { return CHUNK; }

__attribute__((export_name("start"))) int start(int rate) {
    if (lame) lame_close(lame);
    lame = lame_init();
    lame_set_num_channels(lame, 2);
    lame_set_in_samplerate(lame, rate);
    lame_set_out_samplerate(lame, rate);
    lame_set_mode(lame, JOINT_STEREO);
    lame_set_quality(lame, 5);
    lame_set_VBR(lame, vbr_default);
    lame_set_VBR_quality(lame, 3);
    lame_set_disable_reservoir(lame, 1);
    lame_set_write_id3tag_automatic(lame, 0);
    lame_set_bWriteVbrTag(lame, 1);
    return lame_init_params(lame);
}
// each returns how many bytes are in out
__attribute__((export_name("feed")))  int feed(int samples) { return lame_encode_buffer_ieee_float(lame, left, right, samples, out, sizeof out); }
__attribute__((export_name("flush"))) int flush(void) { return lame_encode_flush(lame, out, sizeof out); }
__attribute__((export_name("header"))) int header(void) { return (int)lame_get_lametag_frame(lame, out, sizeof out); }   // replaces the first frame
