// Times laps. A lap counts when the car has passed every checkpoint in order, going the right way.
class Laps {
  constructor(track) { this.track = track; this.start = GAME.road.start; this.reset(); }
  reset() { this.number = 1; this.time = 0; this.running = false; this.passed = 0; this.last = null; this.backwards = 0; }
  get wrongWay() { return this.backwards > GAME.laps.wrongAfter; }

  // `along` is the distance along the road, `forward` the speed along it.
  // Returns null, or { time, counts } when the car crosses the line at the end of a lap.
  update(along, side, forward, dt) {
    const long = this.track.length, share = ((along - this.start) % long + long) % long / long, before = this.last, marks = GAME.laps.checkpoints;
    this.last = share;
    if (this.running) this.time += dt;
    const onRoad = Math.abs(side) < GAME.laps.widest;
    this.backwards = onRoad && forward < -GAME.laps.wrongSpeed ? this.backwards + dt : 0;
    if (before === null || !onRoad) return null;
    if (this.passed < marks && share > (this.passed + 1) / (marks + 1) && share < (this.passed + 2) / (marks + 1)) this.passed++;
    if (before < 1 - GAME.laps.lineWithin || share > GAME.laps.lineWithin) return null;             // not crossing the line forwards
    // a short hop back and forth over the line only starts the clock again
    const ended = this.running && this.passed > 0 ? { time: this.time, counts: this.passed === marks } : null;
    if (ended && ended.counts) this.number++;
    this.running = true; this.time = 0; this.passed = 0;
    return ended;
  }

  static show(seconds) {
    const tenths = Math.floor(seconds * 10), minutes = Math.floor(tenths / 600);
    return `${minutes}:${String(Math.floor(tenths / 10) % 60).padStart(2, '0')}.${tenths % 10}`;
  }
}
