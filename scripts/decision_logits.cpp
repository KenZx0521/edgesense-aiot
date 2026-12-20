// Single-sequence logits for the three Chinese Decision letter tokens (llama.cpp b13368).
#include "llama.h"
#include <iostream>
#include <sstream>
#include <string>

int main(int argc, char **argv) {
    if (argc != 4) return 1;
    ggml_backend_load_all_from_path(argv[1]);
    llama_backend_init();
    auto mp = llama_model_default_params();
    mp.n_gpu_layers = std::stoi(argv[3]);
    auto *model = llama_model_load_from_file(argv[2], mp);
    if (!model) return 2;
    auto cp = llama_context_default_params();
    cp.n_ctx = cp.n_batch = cp.n_ubatch = 1024;
    auto *ctx = llama_init_from_model(model, cp);
    if (!ctx) return 3;
    auto *batch = llama_batch_ext_init(ctx);
    const int vocab = llama_vocab_n_tokens(llama_model_get_vocab(model));
    std::cout << "ready" << std::endl;
    std::string line;
    while (std::getline(std::cin, line)) {
        std::istringstream tokens(line);
        int letters[3];
        for (auto &id : letters) {
            if (!(tokens >> id) || id < 0 || id >= vocab) return 4;
        }
        llama_memory_clear(llama_get_memory(ctx), true);
        llama_batch_ext_clear(batch);
        llama_pos pos = 0;
        llama_token token;
        while (tokens >> token) {
            if (token < 0 || token >= vocab || pos >= 1024) return 5;
            int i = llama_batch_ext_add_token(batch, 0, token);
            if (i < 0 || !llama_batch_ext_set_pos(batch, i, &pos)) return 6;
            ++pos;
        }
        if (!pos || !llama_batch_ext_set_output_logits(batch, pos - 1, true)) return 7;
        if (llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch) != 0) return 8;
        const float *logits = llama_get_logits_ith(ctx, -1);
        if (!logits) return 9;
        std::cout.precision(10);
        for (int id : letters) std::cout << logits[id] << " ";
        std::cout << std::endl;
    }
    llama_batch_ext_free(batch);
    llama_free(ctx);
    llama_model_free(model);
    llama_backend_free();
}
