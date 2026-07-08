// Hint economy. Mirrors NYT Strands: tracing valid non-theme words banks hint
// progress; every WORDS_PER_HINT of them earns one hint. The game orchestrator
// spends hints on a two-stage reveal (highlight a word's letters, then its exact
// placement) — this class only owns the counting.

const WORDS_PER_HINT = 3;   // non-theme words needed to bank one hint

export class Hints {
  constructor() {
    this.bonus = new Set();   // distinct non-theme words found
    this.progress = 0;        // toward the next hint
    this.available = 0;
    this.used = 0;
  }

  // Register a valid non-theme word. Returns true if it banked a new hint.
  registerBonus(word) {
    if (this.bonus.has(word)) return false;
    this.bonus.add(word);
    this.progress += 1;
    if (this.progress >= WORDS_PER_HINT) {
      this.progress = 0;
      this.available += 1;
      return true;
    }
    return false;
  }

  get toNext() { return WORDS_PER_HINT - this.progress; }

  // Spend one banked hint. Returns true if one was available.
  consume() {
    if (this.available <= 0) return false;
    this.available -= 1;
    this.used += 1;
    return true;
  }
}
