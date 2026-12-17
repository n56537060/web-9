// Credentials live only in Worker bindings. Never serialize them into the build.
export function prehrajClient(env, send = fetch, session = {}) {
  // Only plain data may survive between Worker invocations.
  let pending;
  const cookies = session.cookies ??= new Map();
  async function request(url, options) {
    if (Date.now() < session.paused) throw Error('Provider paused');
    const res = await send(url, {...options, redirect:'manual'});
    if (res.status === 429) {
      const after = res.headers.get('Retry-After');
      const until = /^\d+$/.test(after) ? Date.now()+1000*Number(after) : Date.parse(after);
      session.paused = until > Date.now() ? until : Date.now()+600000;
    }
    return res;
  }
  async function web(form, signal) {
    const headers = {Cookie:[...cookies].map(([k,v])=>k+'='+v).join('; ')};
    if (form) Object.assign(headers,{'X-Requested-With':'XMLHttpRequest', Accept:'application/json'});
    const res = await request('https://prehraj.to/'+(form?'?frm=loginDialog-login-loginForm':''),{
      signal, headers, method:form?'POST':'GET', body:form
    });
    const fields = res.headers.getSetCookie?.() ?? res.headers.getAll?.('Set-Cookie')
      ?? (res.headers.get('set-cookie') || '').split(/,(?=\s*[^;,= ]+=)/);
    for (const field of fields) {
      const pair = field.trim().split(';')[0], i = pair.indexOf('=');
      if (i>0) cookies.set(pair.slice(0,i), pair.slice(i+1));
    }
    await res.body?.cancel();
    if (!res.ok) throw Error('Provider session unavailable');
  }
  async function login(signal) {
    if (env.PREHRAJ_TOKEN) return env.PREHRAJ_TOKEN;
    if (!env.PREHRAJ_EMAIL || !env.PREHRAJ_PASSWORD) throw Error('Provider not configured');
    cookies.delete('access_token');
    await web(undefined,signal);
    if (!cookies.get('access_token')) {
      await web(new URLSearchParams({email:env.PREHRAJ_EMAIL,password:env.PREHRAJ_PASSWORD,
        remember_login:'on',login:'Přihlásit se',_do:'loginDialog-login-loginForm-submit'}),signal);
    }
    if (!cookies.get('access_token')) throw Error('Provider login failed');
    return cookies.get('access_token');
  }
  async function api(path, signal) {
    for(let i=0;i<2;i++){
      if(Date.now()<session.paused) throw Error('Provider paused');
      if(!session.token) session.token=await (pending ??= login(signal).finally(()=>{pending=null;}));
      const used=session.token;
      const response=await request('https://prehrajto.cz/api/v2/videos/'+path,{
        signal,headers:{Authorization:'Bearer '+used,Accept:'application/json'}
      });
      const result=await response.json().catch(()=>null);
      if(response.status===401 || result?.code===401){
        if(session.token===used) session.token=null;
        if(!env.PREHRAJ_TOKEN) continue;
      }
      if(!response.ok || result?.code!==200) throw Error('Provider unavailable');
      return result.payload.data;
    }
    throw Error('Session expired');
  }
  return {
    search:(name,signal)=>api('search?'+new URLSearchParams({phrase:name.normalize('NFD').replace(/\p{M}/gu,''),limit:'32',offset:'0'}),signal),
    async resolve(id,signal){
      const data=await api(id+'/download',signal);
      const url=new URL(data.download_link);
      if(url.protocol!=='https:' || !/(^|\.)premiumcdn\.net$/i.test(url.hostname)) throw Error('Unexpected CDN');
      return url.href;
    }
  };
}
