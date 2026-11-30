// Only this public projection crosses from the scorer to the artifact writer.
import {createHash} from 'node:crypto';
export const series='PAGEBENCH_BROKERED_MOBILE_SIMULATED_V4';
export const settings=Object.freeze({form_factor:'mobile',throttling_method:'simulate',fresh_profile:true,
  runner_profile:'GITHUB_HOSTED_UBUNTU_24_04_X64',viewport_width:412,viewport_height:823,device_scale_factor:1.75,
  series,local_observation:'SOURCE_BOUND_PERCENT_SVG_V1',rtt_ms:300,throughput_kbps:800,cpu_multiplier:6,transport:'BUFFERED_HTTP11_IDENTITY_PUBLIC_HEADERS_V2_FIFO6'});
export const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v!==null&&typeof v==='object'
  ?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
export const digest=v=>createHash('sha256').update(canonical(v)).digest('hex');
