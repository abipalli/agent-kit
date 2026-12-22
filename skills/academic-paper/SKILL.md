---
name: academic-paper
model: reasoning
effort: high
description: "Write and review academic papers on applied cryptography, consensus, TEEs and post-quantum cryptography. Use to write, edit or review sections of a research paper, whitepaper or spec, especially LaTeX with protocol design, security analysis or performance evaluation."
---

# Academic Paper Writing and Review

## When to Use

- Writing new sections, paragraphs, or proofs for a research paper
- Reviewing existing paper content for correctness, clarity, and rigor
- Editing LaTeX documents for style consistency and notation
- Generating or updating tables, figures (pgfplots/tikz), and algorithms
- Verifying claims against benchmark data or formal arguments

## Writing Standards

### Voice and Style

- **Active voice** for contributions ("We measure...", "We propose...")
- **Passive voice** for established facts ("X is defined as...", "It has been shown that...")
- **Present tense** for definitions and properties; **past tense** for experimental results
- No contractions, no first-person singular
- Avoid vague qualifiers ("very", "extremely"); use quantified claims with data

### Structure Conventions

| Section | Purpose | Key Elements |
|---------|---------|--------------|
| Introduction | Motivation, contributions, roadmap | Problem statement, contribution bullets, "Organization" paragraph |
| Preliminaries | Notation, definitions, assumptions | Formal definitions in `\begin{definition}` environments |
| Construction | Protocol/system design | Algorithms, diagrams, security arguments |
| Evaluation | Empirical measurements | Tables with exact numbers, pgfplots figures, methodology description |
| Related Work | Positioning vs prior art | Concrete comparisons, not just citations |

### Notation

- Cryptographic objects: calligraphic (`\mathcal{E}`, `\mathcal{D}`) or bold
- Security parameters: `\lambda`, `\kappa`
- Adversary: `\mathcal{A}`
- Negligible functions: `\mathsf{negl}(\lambda)`
- Algorithms/protocols: `\mathsf{Setup}`, `\mathsf{Encrypt}`, `\mathsf{Verify}`
- Computational costs: use standard asymptotic notation or concrete microsecond/millisecond measurements
- Use `\sim` for approximate values, exact values without approximation markers

### LaTeX Conventions

- Use `\paragraph{...}` for named inline subsections (not `\subsubsection` for short topics)
- Tables: `booktabs` (`\toprule`, `\midrule`, `\bottomrule`), no vertical rules
- Figures: `pgfplots` with `\begin{tikzpicture}\begin{axis}[...]...\end{axis}\end{tikzpicture}`
- Cross-references: `Section~\ref{...}`, `Table~\ref{...}`, `Figure~\ref{...}` (non-breaking space)
- Numbers with units: `32\,GiB`, `$\sim$24~TPS`, `$<$1\,ms`
- Thousand separators: `1\,000`, `50\,000`
- Use `\texttt{...}` for code identifiers, function names, config parameters
- Use `$\mathsf{...}$` for formal algorithm/primitive names in math mode

### Evaluation Sections

When writing or updating benchmark results:

1. **Methodology first**: Describe the testbed (hardware, software versions, configuration) before results
2. **On-chain measurement**: Prefer finalized block analysis over client-side send rates
3. **Exact numbers**: Report measured values with precision (e.g., "24.00~TPS", not "about 24 TPS")
4. **Saturation curves**: Show offered vs realized TPS with the ideal $y=x$ reference line
5. **Percentile latencies**: Report p50, p95, p99 — not just averages
6. **Gas utilization**: Include block gas % to show whether gas or compute is the bottleneck
7. **Reproducibility**: State TPS levels, duration, VU count, wallet count, cooldown between runs

### Per-Phase Cost Analysis

When decomposing latency:

- Separate constant-cost (crypto, transport) from variable-cost (EVM execution) components
- Use workload-independence tests to bound variable-cost contributions
- Report residuals explicitly ("host-side overhead = total - measured enclave time")
- Distinguish between the metric being measured (vsock RTT, RPC RTT, block capacity) and the phase it represents

## Review Checklist

When reviewing paper content, check:

### Correctness
- [ ] All numerical claims match the source data (benchmark results, proofs)
- [ ] Security reductions are complete (if reduction-based)
- [ ] Threat model assumptions are stated explicitly
- [ ] Gas calculations are consistent (inner gas + precompile overhead)
- [ ] Block time, tx/block, and TPS are mutually consistent

### Clarity
- [ ] Each section has a clear thesis or finding stated upfront
- [ ] Figures have informative captions that stand alone
- [ ] Tables include units in headers and footnotes for methodology
- [ ] No forward references to undefined terms
- [ ] Notation is consistent across all sections

### Rigor
- [ ] Experimental setup is reproducible from the description alone
- [ ] Error bars or percentile ranges accompany point estimates
- [ ] Comparisons use the same baseline (same hardware, same code version)
- [ ] Limitations and threats to validity are acknowledged

### Domain-Specific (Crypto/Blockchain)
- [ ] Ciphersuite parameters are fully specified (KEM, KDF, AEAD)
- [ ] Key sizes and security levels are stated
- [ ] Post-quantum assumptions are identified (lattice hardness, etc.)
- [ ] Consensus parameters affecting measurements are documented (block time, validator count)
- [ ] EVM gas costs distinguish between L1 gas and inner (enclave) gas
- [ ] TEE attestation model and trust assumptions are explicit

## Common Domain Terminology

| Term | Usage |
|------|-------|
| TEE | Trusted Execution Environment (e.g., AWS Nitro, Intel SGX) |
| KEM | Key Encapsulation Mechanism (e.g., ML-KEM-768, X-Wing) |
| HPKE | Hybrid Public Key Encryption (RFC 9180) |
| PQ / Post-quantum | Resistant to quantum attacks (lattice-based, hash-based) |
| X-Wing | Hybrid KEM combining X25519 + ML-KEM-768 |
| BFT | Byzantine Fault Tolerant consensus |
| EVM | Ethereum Virtual Machine |
| Precompile | Native contract at a fixed address, executed outside the EVM interpreter |
| Vsock | Virtual socket for VM-to-host communication (Nitro Enclaves) |
| Gas | Unit of EVM computation cost |
| TPS | Transactions per second (on-chain finalized, not client send rate) |
| RTT | Round-trip time |
| Saturation curve | Offered load vs realized throughput plot |

## Bibliography

- Use `cryptobib` for standard crypto references (Crypto, Eurocrypt, TCC, etc.)
- Custom references go in a separate `.bib` file (e.g., `mybib.bib`)
- Citation style: `\cite{...}` for inline, alpha style (`[ABC+24]`)
- Always cite the formal version (eprint or proceedings), not blog posts
