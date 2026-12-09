import {channel} from 'node:diagnostics_channel';

const executable = '/opt/google/chrome/chrome';

// Observe only child identity and OS process status during the existing launch call.
export async function observedLaunch(launch, options) {
  const children = [];
  const spawned = channel('child_process');
  const observe = event => children.push(event.process);
  spawned.subscribe(observe);
  try {
    return await launch(options);
  } catch {
    const chrome = children.find(child => child.spawnfile === executable);
    if (!chrome) throw Error('CHROME_LAUNCH_UNCONFIRMED');
    if (!chrome.pid) throw Error('CHROME_SPAWN');
    if (chrome.exitCode !== null || chrome.signalCode !== null) throw Error('CHROME_EXIT_BEFORE_READY');
    throw Error('CDP_STARTUP_AFTER_SPAWN');
  } finally {
    spawned.unsubscribe(observe);
  }
}
