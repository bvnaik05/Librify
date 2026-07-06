// Hint economy. Mirrors NYT Strands: finding real (non-theme) words earns hint
// progress; spend a hint to make one unfound theme word briefly glow. A hint
// nudges discovery — it never solves the word for you.

const WORDS_PER_HINT = 3;   // bonus words needed to bank one hint

export class Hints {
  constructor() {
    this.bonus = new Set();   // distinct bonus words found
    this.progress = 0;        // toward the next hint
    this.available = 0;
    this.used = 0;
  }

  // Returns true if this word banked (or advanced toward) a hint.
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

  // Spend a hint on one still-unfound entry. Returns its cells, or null.
  spend(unfoundEntries) {
    if (this.available <= 0 || !unfoundEntries.length) return null;
    this.available -= 1;
    this.used += 1;
    // Prefer a normal theme word over the spangram, and the shortest first.
    const pool = unfoundEntries.filter(e => !e.spangram);
    const pick = (pool.length ? pool : unfoundEntries)
      .slice().sort((a, b) => a.word.length - b.word.length)[0];
    return pick.cells;
  }
}
