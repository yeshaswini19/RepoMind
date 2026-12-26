
"""Manually labelled retrieval benchmark for RepoMind."""

BENCHMARK_DATASET = [
    {
        "question": "How was Git commit ingestion implemented?",
        "relevant_evidence_ids": [
            "ev_dc6ef707fe88becc5ea3775827c3e914c290fd423a0045cf2025d3e57f855c08",
            "ev_e8e9584dc0936325159997029744723f2768dc93d60f032c829dbf9862e0d531",
            "ev_beb9f6482e3da0299af1242212f3f85765d2d5a0336bb90de29f00e1eb33f1e7",
        ],
    },
    {
        "question": "Which backend package directories were initialized in the initial architecture commit?",
        "relevant_evidence_ids": [
            "ev_5bdb3ac410c4a4610664ed3e0c38814d2aadd91a64f2e6ab6f5c86bfc192940c",
            "ev_fec37aa927cbf2f0cd1adc6eb04e60e3554cc6c2fd69135b4b4956b7383ce7b5",
            "ev_98f3b2d488043e5bc676b15c97c22006fc2c1e03a7aa842e681377232eed3383",
            "ev_fd2cde948229256ae2a5a46e46d60f60a518975bc5715ec11ba7df0de88da2b6",
            "ev_14abb707bf2f694f22aebdbc2275881a68dc14485b0a701a4ab5f8ea7820d6bb",
            "ev_3ed699e2c9ceddd87e1cf4b74def644b33379e8662d14a194a00f3a8ce399dc4",
            "ev_31dc84a1153d3feff6fe649b041cff14b78ecddd747ec7b2d78653b3da756cb0",
        ],
    },
    {
        "question": "Which files were introduced for Git commit ingestion?",
        "relevant_evidence_ids": [
            "ev_e8e9584dc0936325159997029744723f2768dc93d60f032c829dbf9862e0d531",
            "ev_beb9f6482e3da0299af1242212f3f85765d2d5a0336bb90de29f00e1eb33f1e7",
        ],
    },
]
