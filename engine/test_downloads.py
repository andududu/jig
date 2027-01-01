"""Read the same CSV the buttons produce, including starts without a result."""
import csv
import io
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "needs Node for the page's CSV writer")
class TestDownload(unittest.TestCase):
    def sheet(self, state):
        script = """
globalThis.location = new URL('http://localhost/');
globalThis.fetch = async () => ({ok:true, json:async () => ({
  bodies:{}, tasks:{}, brains:{}, grippers:2,
})});
const {sheet, batchRows, batchFile, canRecord, catalog, exportRow} = await import('./web/ui.js');
catalog.brains = {watch:{}, "trained-a":{}, wristcam:{}};
if (canRecord("trained-a") || canRecord("wristcam") || !canRecord("watch")) throw Error("Invalid replay choice");
catalog.replay_brains = ["other"];
if (canRecord("watch") || !canRecord("other")) throw Error("Ignored server replay rule");
const config = {task:'tray', body:'panda', brain:'watch', seed:3, settings:{shift:0}};
const old = {id:"old", config, passed:false};
const found = await exportRow(old, async () => ({passed:true, made_with:{jig:"A"}, rows:[[1]]}));
if (found.passed || found.rows || found.made_with.jig !== "A") throw Error("Lost original summary");
if (await exportRow(old, async () => {throw Error("old file missing")}) !== old) throw Error("Lost index row");
const check = {key:'off', unit:'mm', got:0};
const runs = [{config, made_with:{jig:"real",mujoco:"3"}, passed:true, checks:[check]}, {config:{...config, seed:4, settings:{shift:2}}},
              {config, error:'No answer, try again.', unanswered:true},
              {config, passed:false, checks:[check], why:'Too far.'}];
const batch = {id:"test", state:process.argv[1], runs, object_sources:{shift:{kind:"measured",value:0}}};
const out = batchFile(batch);
if (out.runs.length !== 4 || !out.simulated || !out.runs[1].why) throw Error("Missing start");
process.stdout.write(sheet(batchRows(batch)));
"""
        data = subprocess.check_output(["node", "--input-type=module", "-e", script, state],
                                       cwd=Path(__file__).parent, text=True)
        return list(csv.DictReader(io.StringIO(data)))

    def test_no_answer_and_no_result_are_neither_pass_nor_fail(self):
        rows = self.sheet("stopped")
        self.assertEqual([r["passed"] for r in rows], ["true", "", "", "false"])
        self.assertEqual([r["result"] for r in rows], ["Passed", "No result", "No result", "Failed"])
        self.assertEqual([r["off_mm"] for r in rows], ["0", "", "", "0"])
        self.assertEqual(rows[1]["seed"], "4")
        self.assertEqual(rows[0]["shift_basis"], "measured")
        self.assertEqual(rows[1]["shift_basis"], "test input")
        self.assertEqual(rows[0]["jig_version"], "real")
        self.assertEqual(rows[3]["jig_version"], "not recorded")
        self.assertEqual(rows[0]["simulator_version"], "3")
        self.assertEqual(rows[1]["gripper_settings"], "")
        self.assertIn("stopped", rows[1]["reason"])
        self.assertEqual(rows[2]["reason"], "No answer, try again.")
        self.assertEqual(rows[3]["reason"], "Too far.")
        self.assertTrue(rows[3]["link"].endswith("#/batch/test/4"))
        for state in ("late", "running", "waiting", "broken", "done"):
            row = self.sheet(state)[1]
            self.assertTrue(row["reason"])
            self.assertEqual(row["batch_state"], state)

    def test_wrist_peak_from_old_samples(self):
        script = """
import assert from 'node:assert/strict';
import {wristPeak} from './web/wrist.js';
const old = {most:{force:5}, rows:[[0,3,0,0,-3,4,0],[1,0,4,0,0,0,1]]};
assert.deepEqual(wristPeak(old), {force:4, torque:5});
assert.equal(wristPeak({most:old.most}), null);
assert.equal(wristPeak({peak:old.most}), old.most);
"""
        subprocess.run(["node", "--input-type=module", "-e", script], cwd=Path(__file__).parent, check=True)

    def test_sensor_and_film_metadata(self):
        script = """
import assert from 'node:assert/strict';
import {wristTable} from './web/wrist.js';
import {filmNote} from './web/file-notes.js';
const config = {task:'tray', body:'panda', brain:'watch', seed:0, told:{address:"private"}};
const run = {config, id:"test", made_with:{jig:"ABC", mujoco:"3.1"}};
const sensor = {sensor:"w", rows:[[0,0,4,3,0,0,0]], columns:["t","fx","fy","fz","tx","ty","tz"],
  units:{fx:"N",fy:"N",fz:"N",tx:"N m",ty:"N m",tz:"N m"}};
const [head,row] = wristTable(sensor,run,{simulator:"mujoco"});
assert.deepEqual(row.slice(0,7),sensor.rows[0]);
assert.equal(row[head.indexOf("peak_force_N")],5);
assert.equal(row[head.indexOf("seed")],0);
assert.equal(JSON.parse(filmNote([run])).runs[0].simulator_version,"3.1");
assert.ok(!filmNote([run]).includes("private"));
"""
        subprocess.run(["node", "--input-type=module", "-e", script], cwd=Path(__file__).parent, check=True)

    def test_report_names_distinguish_hands_and_force(self):
        script = """
import assert from 'node:assert/strict';
import {reportName, differences} from './web/file-notes.js';
const setup = {id:'one', object:'Shampoo / oval', arm:'Kinova Gen3', hand:'Robotiq 2F-85', force:'127.5 N', sim:'MuJoCo', brain:'watch'};
const other = {...setup, id:'two', hand:'Franka Hand', force:'50 N'};
const single = reportName('tray', [setup]);
for (const word of ['Shampoo-oval','Kinova-Gen3','Robotiq-2F-85','127.5-N','MuJoCo','one.html']) assert.ok(single.includes(word));
assert.notEqual(single,reportName('tray',[{...setup,id:'second'}]));
const pair = reportName('tray', [setup, other]);
assert.ok(pair.includes('Franka-Hand') && pair.includes('50-N') && pair.includes('Robotiq'));
assert.deepEqual(differences([setup,other]), ['Robotiq 2F-85 · 127.5 N','Franka Hand · 50 N']);
assert.deepEqual(differences([{...setup, inputs:{mass:'Weight 20 g'}}, {...setup, inputs:{mass:'Weight 50 g'}}]),
                 ['Weight 20 g', 'Weight 50 g']);
assert.ok(reportName('tray',[{...setup,object:'a'.repeat(900)},other]).length<255);
"""
        subprocess.run(["node", "--input-type=module", "-e", script], cwd=Path(__file__).parent, check=True)
