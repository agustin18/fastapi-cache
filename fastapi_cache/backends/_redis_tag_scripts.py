"""Private standalone Redis tag protocol (T2a). No dynamic Lua source."""

ROOT = "__fastapi_cache_tags_v1__"
KEYS = tuple(ROOT + ":" + name for name in (
    "control", "entries", "expiry", "reverse", "tickets", "ticket-expiry", "scope-tickets",
))
MAGIC = b"\xfffastapi-cache-tag-v1\x00"

SCRIPT = r"""
local C,E,X,R,T,Y,S = unpack(KEYS)
local op, fresh, token, key, ns, scope, tags, ttl, payload = unpack(ARGV)
local magic = string.char(255)..'fastapi-cache-tag-v1'..string.char(0)
local app = '__fastapi_cache_app_v1__:'
local root = '__fastapi_cache_tags_v1__'
local function check(ok)
    if not ok then error('tag protocol integrity or argument failure') end
end
local function hex(v,n)
    return type(v)=='string' and #v==n and not string.find(v,'[^0-9a-f]')
end
local function integer(v,lo,hi)
    local n=tonumber(v)
    check(n and n==math.floor(n) and n>=lo and n<=hi)
    return n
end
local function parts(k)
    local a,b,c=string.match(k,'^'..app..'([a-z0-9][a-z0-9_-]*):([0-9a-f]+):([0-9a-f]+)$')
    if not a or #a>64 or not hex(b,64) or not hex(c,64) then return nil end
    return app..a,app..a..':'..b
end
local function taglist(v)
    local out={}
    for name in string.gmatch(v,'[^,]+') do
        check(#name<=64 and string.match(name,'^[a-z0-9][a-z0-9_-]*$'))
        check(#out<8 and (#out==0 or out[#out]<name))
        out[#out+1]=name
    end
    check(#out>0 and table.concat(out,',')==v)
    return out
end
local function reserved(k)
    return k==root or string.sub(k,1,#root+1)==root..':'
end
local function range(z,prefix)
    return redis.call('ZRANGEBYLEX',z,'['..prefix,'['..prefix..string.char(255))
end
local function typ(k)
    return redis.call('TYPE',k).ok
end
local function score(z,k,n)
    local v=redis.call('ZSCORE',z,k)
    check(v and tonumber(v)==n)
end
local tm=redis.call('TIME')
local now=tonumber(tm[1])*1000+math.floor(tonumber(tm[2])/1000)
local maxclock=9007199254740000
check(now>0 and now<maxclock-3720000)
local deadline,inc,ec,mc,bc,tc
local present=0
for _,k in ipairs(KEYS) do
    if typ(k)~='none' then present=present+1 end
end
if present==0 then
    inc=fresh
    deadline=now+120000
    ec,mc,bc,tc=0,0,0,0
else
    check(present==7 and typ(C)=='hash' and typ(E)=='hash' and typ(T)=='hash')
    check(typ(X)=='zset' and typ(R)=='zset' and typ(Y)=='zset' and typ(S)=='zset')
    local c=redis.call('HMGET',C,'schema','inc','health','deadline','entries','members','bytes','tickets')
    check(redis.call('HLEN',C)==8 and c[1]=='1' and hex(c[2],32) and c[3]=='ready')
    inc=c[2]
    deadline=integer(c[4],now+1,maxclock)
    ec=integer(c[5],0,4096)
    mc=integer(c[6],0,32768)
    bc=integer(c[7],0,67108864)
    tc=integer(c[8],0,1024)
    check(redis.call('HGET',E,'!')==inc and redis.call('HGET',T,'!')==inc)
    score(X,'!'..inc,0); score(R,'!'..inc,0); score(Y,'!'..inc,0); score(S,'!'..inc,0)
    check(redis.call('HLEN',E)==ec+1 and redis.call('ZCARD',X)==ec+1)
    check(redis.call('ZCARD',R)==mc+1 and redis.call('HLEN',T)==tc+1)
    check(redis.call('ZCARD',Y)==tc+1 and redis.call('ZCARD',S)==tc+1)
    for _,k in ipairs(KEYS) do check(redis.call('PEXPIRETIME',k)==deadline) end
end
check(hex(fresh,32))
local function entry(k)
    local raw=redis.call('HGET',E,k)
    if not raw then return nil end
    local sc,n=parts(k)
    check(sc)
    local expiry,size,nonce,list=string.match(raw,'^(%d+)|(%d+)|([0-9a-f]+)|([a-z0-9_,%-]+)$')
    expiry=integer(expiry,1,deadline-120000)
    size=integer(size,0,262144)
    check(hex(nonce,32))
    local names=taglist(list)
    score(X,k,expiry)
    for _,name in ipairs(names) do score(R,n..'|'..name..'|'..k,0) end
    local pttl=redis.call('PTTL',k)
    if pttl~=-2 then
        check(expiry>now and typ(k)=='string' and pttl>0)
        check(redis.call('PEXPIRETIME',k)==expiry)
        check(redis.call('STRLEN',k)==#magic+32+size)
        check(redis.call('GETRANGE',k,0,#magic+31)==magic..nonce)
    end
    return {key=k,scope=sc,ns=n,expiry=expiry,size=size,nonce=nonce,list=list,names=names,live=pttl>0,pttl=pttl}
end
local function ticket(id)
    check(hex(id,32))
    local raw=redis.call('HGET',T,id)
    if not raw then return nil end
    local k,list,epoch,expiry=string.match(raw,'^([^|]+)|([^|]+)|([0-9a-f]+)|(%d+)$')
    check(k and epoch==inc)
    local sc=parts(k)
    check(sc)
    taglist(list)
    expiry=integer(expiry,1,deadline-120000)
    score(Y,id,expiry); score(S,sc..'|'..id,0)
    return {id=id,key=k,list=list,scope=sc,expiry=expiry}
end
local er, tr = {}, {}
local function plan_entry(k,required)
    if er[k] then return er[k] end
    local e=entry(k)
    check(e or not required)
    if e then er[k]=e end
    return e
end
local function plan_ticket(id,required)
    if tr[id] then return tr[id] end
    local t=ticket(id)
    check(t or not required)
    if t then tr[id]=t end
    return t
end
local function fence(sc)
    if present==0 then return end
    if sc=='' then
        for _,id in ipairs(redis.call('HKEYS',T)) do
            if id~='!' then plan_ticket(id,true) end
        end
    else
        local prefix=sc..'|'
        for _,member in ipairs(range(S,prefix)) do
            local t=plan_ticket(string.sub(member,#prefix+1),true)
            check(t.scope==sc)
        end
    end
end
local function purge()
    if present==0 then return end
    for _,k in ipairs(redis.call('ZRANGEBYSCORE',X,1,now,'LIMIT',0,64)) do
        local e=plan_entry(k,true)
        check(e.expiry<=now and not e.live)
    end
    for _,id in ipairs(redis.call('ZRANGEBYSCORE',Y,1,now,'LIMIT',0,64)) do
        check(plan_ticket(id,true).expiry<=now)
    end
end
local function begin(until_ms)
    if present==0 then
        deadline=math.max(deadline,until_ms)
        redis.call('HSET',C,'schema','1','inc',inc,'health','dirty',
            'deadline',deadline,'entries',0,'members',0,'bytes',0,'tickets',0)
        check(redis.call('PEXPIREAT',C,deadline)==1)
        redis.call('HSET',E,'!',inc)
        redis.call('HSET',T,'!',inc)
        for _,z in ipairs({X,R,Y,S}) do redis.call('ZADD',z,0,'!'..inc) end
    else
        redis.call('HSET',C,'health','dirty')
        deadline=math.max(deadline,until_ms)
        check(redis.call('PEXPIREAT',C,deadline)==1)
    end
    for _,k in ipairs(KEYS) do check(redis.call('PEXPIREAT',k,deadline)==1) end
end
local function apply()
    for k,e in pairs(er) do
        if e.live then redis.call('DEL',k) end
        redis.call('HDEL',E,k); redis.call('ZREM',X,k)
        for _,name in ipairs(e.names) do redis.call('ZREM',R,e.ns..'|'..name..'|'..k) end
        ec=ec-1; mc=mc-#e.names; bc=bc-e.size
    end
    for id,t in pairs(tr) do
        redis.call('HDEL',T,id); redis.call('ZREM',Y,id)
        redis.call('ZREM',S,t.scope..'|'..id)
        tc=tc-1
    end
end
local function finish()
    check(ec>=0 and ec<=4096 and mc>=0 and mc<=32768 and bc>=0 and bc<=67108864 and tc>=0 and tc<=1024)
    redis.call('HSET',C,'deadline',deadline,'entries',ec,'members',mc,'bytes',bc,'tickets',tc)
    redis.call('HSET',C,'health','ready')
end
local function counts()
    local a,b,c,d=ec,mc,bc,tc
    for _,e in pairs(er) do a=a-1; b=b-#e.names; c=c-e.size end
    for _ in pairs(tr) do d=d-1 end
    check(a>=0 and b>=0 and c>=0 and d>=0)
    return a,b,c,d
end
if op=='lookup' then
    local sc,n=parts(key)
    check(sc and n==ns and sc==scope and hex(token,32))
    taglist(tags)
    check(ttl=='0' or ttl=='1')
    local e=entry(key)
    if e then check(e.list==tags) end
    if e and e.live and e.pttl>=1000 and ttl=='0' then
        return {math.floor(e.pttl/1000),redis.call('GETRANGE',key,#magic+32,-1),false}
    end
    purge()
    local _,_,_,remaining=counts()
    if remaining>=1024 then return {0,false,false} end
    check(not ticket(token))
    local expires=now+120000
    begin(expires+120000); apply()
    redis.call('HSET',T,token,key..'|'..tags..'|'..inc..'|'..string.format('%.0f',expires))
    redis.call('ZADD',Y,expires,token)
    redis.call('ZADD',S,0,scope..'|'..token)
    tc=tc+1; finish()
    return {0,false,inc}
elseif op=='store' then
    local sc,n=parts(key)
    check(sc and sc==scope and n==ns and hex(token,32) and hex(ARGV[10],32))
    local names=taglist(tags)
    local seconds=integer(ttl,1,3600)
    local t=ticket(token)
    if not t or inc~=ARGV[10] or t.expiry<=now then return 0 end
    check(t.key==key and t.list==tags and t.scope==scope)
    if #payload>262144 then return 0 end
    purge()
    plan_ticket(token,true)
    local old=plan_entry(key,false)
    local a,b,c=counts()
    if a>=4096 or b+#names>32768 or c+#payload>67108864 then return 0 end
    local expires=now+seconds*1000
    -- Unindexed raw bytes at this reserved key can be replaced, but never
    -- read as a tagged hit. Indexed prior value is removed by apply().
    begin(expires+120000); apply()
    redis.call('HSET',E,key,string.format('%.0f',expires)..'|'..#payload..'|'..fresh..'|'..tags)
    redis.call('ZADD',X,expires,key)
    for _,name in ipairs(names) do redis.call('ZADD',R,0,ns..'|'..name..'|'..key) end
    ec=ec+1; mc=mc+#names; bc=bc+#payload
    redis.call('SET',key,magic..fresh..payload,'PXAT',string.format('%.0f',expires))
    finish()
    return 1
elseif op=='release' then
    check(hex(token,32) and hex(ARGV[10],32))
    if present==0 or inc~=ARGV[10] or not plan_ticket(token,false) then return 0 end
    purge(); begin(deadline); apply(); finish(); return 1
elseif op=='invalidate' then
    local sc,n=parts(ns..':'..string.rep('0',64))
    check(sc and sc==scope and n==ns)
    local names=taglist(tags)
    if present==0 then return 0 end
    local count=0
    for _,name in ipairs(names) do
        local prefix=ns..'|'..name..'|'
        for _,member in ipairs(range(R,prefix)) do
            local k=string.sub(member,#prefix+1)
            local seen=er[k]
            local e=plan_entry(k,true)
            check(e.ns==ns and string.find(','..e.list..',',','..name..',',1,true))
            if not seen and e.live then count=count+1 end
        end
    end
    fence(scope); purge()
    begin(deadline); apply(); finish(); return count
elseif op=='rawget' then
    check(parts(key) and not reserved(key))
    local e=entry(key)
    if e then
        if e.live then return {math.floor(e.pttl/1000),redis.call('GETRANGE',key,#magic+32,-1)} end
        return {0,false}
    end
    local v=redis.call('GET',key)
    if not v or string.sub(v,1,#magic)==magic then return {0,false} end
    return {redis.call('TTL',key),v}
elseif op=='rawset' then
    check(parts(key) and not reserved(key) and string.sub(payload,1,#magic)~=magic)
    if ttl~='' then integer(ttl,1,math.floor((maxclock-now)/1000)) end
    plan_entry(key,false)
    purge()
    if present~=0 then begin(deadline); apply() end
    if ttl=='' then redis.call('SET',key,payload) else redis.call('SET',key,payload,'EX',ttl) end
    if present~=0 then finish() end
    return 1
elseif op=='fence' then
    if present==0 then return 0 end
    fence(scope); purge()
    begin(deadline); apply(); finish(); return 0
elseif op=='clear' then
    check(#ARGV>=10 and #ARGV<=509)
    -- ARGV[10..] contain exact keys; namespace path supplies literal
    -- boundary, exact/no-arg path supplies a conservative scope fence.
    local count=0
    local raw={}
    for i=10,#ARGV do
        local k=ARGV[i]
        check(not reserved(k) and (ns=='' or string.sub(k,1,#ns+1)==ns..':'))
        if not raw[k] then
            raw[k]=true
            if redis.call('EXISTS',k)==1 then count=count+1 end
            plan_entry(k,false)
        end
    end
    if ttl=='1' then fence(scope) end
    purge()
    if present~=0 then begin(deadline); apply() end
    for k in pairs(raw) do redis.call('UNLINK',k) end
    if present~=0 then finish() end
    return count
end
error('unknown tag protocol operation')
"""
