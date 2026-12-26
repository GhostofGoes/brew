// What the OpenPLC runtime gives its S7 plugin, for test_openplc_s7.py: the process
// image, its lock, and the journal of writes. A write is applied at once, where the
// runtime waits for the next scan. The table numbers are the journal's (plugin_types.h):
// 0 to 2 BOOL, 5 to 7 INT, 8 to 10 DINT, 11 to 13 LINT, each input, output, memory.
#include <cstring>

#include "plugin_types.h"

extern "C" int init(void *);
extern "C" int start_loop(void);
extern "C" void cleanup(void);

namespace {

constexpr int COUNT = 256;  // elements in each table
IEC_BOOL bits[3][COUNT][8];
IEC_BOOL *bit_at[3][COUNT][8];
IEC_UINT ints[3][COUNT];
IEC_UINT *int_at[3][COUNT];
IEC_UDINT dints[3][COUNT];
IEC_UDINT *dint_at[3][COUNT];
IEC_ULINT lints[3][COUNT];
IEC_ULINT *lint_at[3][COUNT];
int writes;

void nothing() {}
int put(int type, int index, int bit, unsigned long long value) {
    if (index < 0 || index >= COUNT) return -1;
    ++writes;
    if (type <= 2) bits[type][index][bit] = value != 0;
    else if (type <= 7) ints[type - 5][index] = static_cast<IEC_UINT>(value);
    else if (type <= 10) dints[type - 8][index] = static_cast<IEC_UDINT>(value);
    else lints[type - 11][index] = value;
    return 0;
}
int put_bool(int type, int index, int bit, int value) { return put(type, index, bit, value); }
int put_int(int type, int index, int value) { return put(type, index, 0, value); }
int put_dint(int type, int index, unsigned int value) { return put(type, index, 0, value); }
int put_lint(int type, int index, unsigned long long value) { return put(type, index, 0, value); }

}  // namespace

extern "C" {

int stub_start(const char *config) {
    plugin_runtime_args_t args;
    std::memset(&args, 0, sizeof(args));
    for (int area = 0; area < 3; ++area) {
        for (int i = 0; i < COUNT; ++i) {
            for (int bit = 0; bit < 8; ++bit) bit_at[area][i][bit] = &bits[area][i][bit];
            int_at[area][i] = &ints[area][i];
            dint_at[area][i] = &dints[area][i];
            lint_at[area][i] = &lints[area][i];
        }
    }
    args.bool_input = bit_at[0];
    args.bool_output = bit_at[1];
    args.bool_memory = bit_at[2];
    args.int_input = int_at[0];
    args.int_output = int_at[1];
    args.int_memory = int_at[2];
    args.dint_input = dint_at[0];
    args.dint_output = dint_at[1];
    args.dint_memory = dint_at[2];
    args.lint_input = lint_at[0];
    args.lint_output = lint_at[1];
    args.lint_memory = lint_at[2];
    args.image_lock = nothing;
    args.image_unlock = nothing;
    args.buffer_size = COUNT;
    args.bits_per_buffer = 8;
    args.journal_write_bool = put_bool;
    args.journal_write_int = put_int;
    args.journal_write_dint = put_dint;
    args.journal_write_lint = put_lint;
    std::strncpy(args.plugin_specific_config_file_path, config, sizeof(args.plugin_specific_config_file_path) - 1);
    return init(&args) == 0 ? start_loop() : -1;
}

void stub_stop(void) { cleanup(); }

unsigned long long stub_get(int type, int index, int bit) {
    if (type <= 2) return bits[type][index][bit];
    if (type <= 7) return ints[type - 5][index];
    if (type <= 10) return dints[type - 8][index];
    return lints[type - 11][index];
}

void stub_set(int type, int index, int bit, unsigned long long value) { put(type, index, bit, value); }

// How many variables the plugin has written so far.
int stub_writes(void) { return writes; }
}
