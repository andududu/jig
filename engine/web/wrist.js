// Earlier runs kept the length of a vector made of three separate maxima.
// Recover the largest reading that actually occurred from the saved samples.
export function wristPeak(w) {
  if (w.peak) return w.peak;
  if (!w.rows?.length) return null;
  let force = 0, torque = 0;
  for (const [, x, y, z, a, b, c] of w.rows) {
    force = Math.max(force, Math.hypot(x, y, z));
    torque = Math.max(torque, Math.hypot(a, b, c));
  }
  return { force: +force.toFixed(2), torque: +torque.toFixed(3) };
}

// Keep the seven original columns first. These measurements are in the sensor frame.
export function wristTable(w, run, versions) {
  const peak = wristPeak(w);
  const head = w.columns.map((c) => c === "t" ? "time_s" : `${c}_${w.units[c].replace(" ", "")}`);
  const info = {
    run: run.id, sensor: w.sensor, seed: run.config.seed, simulated: true, ...versions,
    rate_Hz: w.hz, zeroed: w.zeroed, noise: w.noise, quantized: w.steps, any_clipping: w.beyond_range,
    peak_force_N: peak?.force, peak_torque_Nm: peak?.torque,
  };
  return [[...head, ...Object.keys(info)], ...w.rows.map((row) => [...row, ...Object.values(info)])];
}
