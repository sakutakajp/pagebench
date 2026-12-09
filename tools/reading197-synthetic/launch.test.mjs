import test from 'node:test';
import assert from 'node:assert/strict';
import {channel} from 'node:diagnostics_channel';
import {observedLaunch} from './launch.mjs';

test('preserves successful launch without altering options or the browser', async () => {
  const options = Object.freeze({pipe:true});
  const browser = {};
  assert.equal(await observedLaunch(async value => { assert.equal(value, options); return browser; }, options), browser);
});

test('launch status never forwards private process or transport messages', async () => {
  const events = channel('child_process');
  for (const [child, expected] of [
    [undefined, 'CHROME_LAUNCH_UNCONFIRMED'],
    [{spawnfile:'/different'}, 'CHROME_LAUNCH_UNCONFIRMED'],
    [{spawnfile:'/opt/google/chrome/chrome'}, 'CHROME_SPAWN'],
    [{spawnfile:'/opt/google/chrome/chrome',pid:10,exitCode:1,signalCode:null}, 'CHROME_EXIT_BEFORE_READY'],
    [{spawnfile:'/opt/google/chrome/chrome',pid:10,exitCode:null,signalCode:null}, 'CDP_STARTUP_AFTER_SPAWN'],
  ]) {
    const launch = async () => {
      if (child) events.publish({process:child});
      throw Error('private-content');
    };
    await assert.rejects(observedLaunch(launch, {}), {message:expected});
  }
});
