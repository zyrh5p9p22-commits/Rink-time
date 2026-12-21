"""Fetch public schedules. Run from the repository root. No account or key required."""
import json, re, subprocess, calendar, os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from lxml import html

TODAY = datetime.now(ZoneInfo("America/New_York")).date()
OUT = Path('site/updates.js')
CONCORD = 'ma-west-concord-valley-sports-arena'
URLS = dict(zip(['burns','loconte','belmont','woburn'],["https://arlingtonma.myrec.com/info/calendar/list.aspx?AreaID=14534&FacilityID=13439","https://medfordma.myrec.com/info/calendar/list.aspx?AreaID=0&FacilityID=14780","https://belmontma.myrec.com/info/calendar/mobile.aspx?AreaID=0&CartID=&FacilityID=14863&GUID=&rtype=","https://woburnma.myrec.com/info/activities/program_details.aspx?ProgramID=30397"]))
CLOCK = r'(\d{1,2}:\d\d\s*[ap]m)'
RANGE = re.compile(CLOCK+r'\s*[-–]\s*'+CLOCK,re.I)

def fetch(url):
    raw = subprocess.check_output(['curl','-fsSL','--proto','=https','--max-time','35','--retry','2',url],timeout=115)
    return html.fromstring(raw.decode('utf8',errors='replace'))

def clean(s):
    return ' '.join(s.split())

def clock(s):
    return datetime.strptime(re.sub(r'\s','',s).upper(),'%I:%M%p').strftime('%H:%M')

def municipal(key,doc):
    day=None
    result=[]
    for tr in doc.xpath('//tr'):
        cells=[clean(' '.join(td.itertext())) for td in tr.xpath('./td|./th')]
        if not cells: continue
        if key=='woburn':
            if not re.search(r'public skating ticket', ' '.join(cells),re.I): continue
            timecell=next((c for c in cells if RANGE.search(c)), '')
            hit=re.search(r'\d+/\d+/\d{4}',timecell)
            if not hit: continue
            day=datetime.strptime(hit[0],'%m/%d/%Y').date()
            title='Public Skating'
        else:
            if re.fullmatch(r'[A-Za-z]+ [A-Za-z]+ \d+, \d{4}',cells[0]):
                day=datetime.strptime(cells[0],'%A %B %d, %Y').date()
                continue
            if not day or len(cells)<2: continue
            timecell=cells[0]
            title=cells[1].split('Public Skating is available')[0].strip()
        m=RANGE.search(timecell)
        if not m or not TODAY<=day<=TODAY+timedelta(days=35): continue
        if re.search(r'cancel|closed|private|no public|no stick',title,re.I): continue
        if re.search(r'stick\s*(?:&|and|n|\+)\s*puck|stick (?:time|practice)',title,re.I):
            typ='stick'
            label=next((s for s in ['Family','Women','Men','Kids','Youth','Adult','Girls'] if re.search(r'\b'+s,title,re.I)), '')
            label=(label+' Stick & Puck').strip()
            grade=re.search(r'Grades [K0-9]+-[0-9]+',title,re.I)
            if grade: label+=' ('+grade[0]+')'
        elif re.match(r'public skat(?:e|ing)\b',title,re.I):
            typ,label='skate','Public Skating'
        else: continue
        result.append([key,day.isoformat(),clock(m[1]),clock(m[2]),typ,label])
    return result

def reading(doc,typ):
    result=[]
    for p in doc.xpath('//p|//h2|//h3'):
        text=clean(' '.join(p.itertext())).upper().replace('NOON','PM')
        m=re.fullmatch(r'(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY)S?\s+(\d{1,2}(?::\d\d)?)\s*(AM|PM)?\s*[-–]\s*(\d{1,2}(?::\d\d)?)\s*(AM|PM)',text)
        if not m: continue
        def hm(val,ap): return clock(val+('' if ':' in val else ':00')+ap)
        start,end=hm(m[2],m[3] or m[5]),hm(m[4],m[5])
        if not start<end: raise ValueError('Ambiguous Reading times')
        dow=(list(calendar.day_name).index(m[1].title())+1)%7
        result.append(['burbank',dow,start,end,typ,'Stick Practice' if typ=='stick' else 'Public Skating','Confirm school holidays'])
    if len(result)<2: raise ValueError('Check Reading schedule format')
    return result

CONCORD_DAYS = 35

def concord_months(start, end):
    month = start.replace(day=1)
    while month <= end:
        yield month
        month += timedelta(days=calendar.monthrange(month.year, month.month)[1])

def parse_grid(frame, typ, first):
    # Only read the requested month's own cells. Adjacent cells reuse day numbers.
    month=frame.locator('.cl-header__title').first.inner_text().strip()
    if month.lower()!=first.strftime('%B %Y').lower():
        raise ValueError('Calendar month unavailable')
    grid=frame.locator('.cl-view-month__day:not(.cl-is-outofrange)').evaluate_all("""cells=>cells.map(c=>[
        c.querySelector('.cl-view-month__day__header__date').textContent.trim(),
        [...c.querySelectorAll('.cl-view-month__day__event')].map(e=>[
            e.querySelector('.cl-view-month__day__event__time').textContent.trim(),
            e.querySelector('.cl-view-month__day__event__text').textContent.trim()
        ])
    ])""")
    return concord_rows(grid, typ, first)

def concord_rows(grid, typ, first):
    days = calendar.monthrange(first.year, first.month)[1]
    if [int(d) for d, _ in grid] != list(range(1, days+1)):
        raise ValueError('Incomplete Concord month')
    result=[]
    for d,events in grid:
        day=first.replace(day=int(d))
        if not TODAY <= day <= TODAY+timedelta(days=CONCORD_DAYS): continue
        for start,text in events:
            m=re.match(r'to\s*'+CLOCK,text,re.I)
            if not m or re.search('cancel|closed',text,re.I): continue
            label='Public Skating · Rink 1' if typ=='skate' else 'All-ages Stick Time · Rink 2'
            if 'enter through rink 1' in text.lower(): label+=' · Enter through Rink 1'
            result.append([CONCORD,day.isoformat(),clock(start),clock(m[1]),typ,label])
    return result

def concord():
    from playwright.sync_api import sync_playwright, TimeoutError as CalendarTimeout
    with sync_playwright() as p:
        b=p.chromium.launch(headless=True)
        page=b.new_page(timezone_id='America/New_York')
        result=[]
        for path,typ in [('public-skating','skate'),('stick-time-1','stick')]:
            page.goto('https://www.valleysportsconcord.com/'+path,wait_until='domcontentloaded',timeout=60000)
            el=page.locator('iframe[src*="eventscalendar"]').first
            el.scroll_into_view_if_needed(timeout=45000)
            frame=el.element_handle().content_frame()
            frame.get_by_text('Mon',exact=True).first.wait_for(timeout=40000)
            rows = []
            for first in concord_months(TODAY, TODAY+timedelta(days=CONCORD_DAYS)):
                if first != TODAY.replace(day=1):
                    frame.locator('.cl-header__navigation__button').last.click(timeout=10000)
                title = first.strftime('%B %Y')
                frame.locator('.cl-header__title').filter(has_text=title).first.wait_for(timeout=15000)
                # A new grid can render before its event data. Never accept old
                # spillover cells as proof that the new month finished loading.
                try:
                    frame.locator('.cl-view-month__day:not(.cl-is-outofrange) .cl-view-month__day__event__text').first.wait_for(timeout=20000)
                except CalendarTimeout:
                    print('::warning::No posted events in', title, typ)
                rows.extend(parse_grid(frame, typ, first))
            if not rows:
                raise ValueError('No future Concord sessions for '+typ)
            result.extend(rows)
        b.close()
    return result

FLYNN='ma-medford-flynn-memorial-rink'
FLY_URL='https://flynn.frontline-connect.com/monthlysched.cfm?fac=flynn&facid=1&session=8'
WAR_URL='https://warrior.finnlyconnect.com/schedule/20'
HALIX='https://fmc.myhalix.io/pages/publicskatingcalendars.'

def warrior(doc):
    # Only the public schedule's explicitly advertised sessions, never private ice.
    text=next(t for t in doc.xpath('//script/text()') if '_onlineScheduleList = [' in t)
    data=json.JSONDecoder().raw_decode(text.split('_onlineScheduleList = ',1)[1].lstrip())[0]
    rows=[]
    for e in data:
        name=e['EventTypeName']
        typ={'Public Skating':'skate','Public Hockey':'hockey','Freestyle':'freestyle'}.get(name)
        if not typ or e.get('Closed') or re.search('cancel',str(e.get('ScheduleNotes')),re.I):continue
        a,b=[datetime.fromisoformat(e['Event'+k+'Time']) for k in ['Start','End']]
        if a.date()==b.date() and TODAY<=a.date()<=TODAY+timedelta(days=35):
            rows.append(['warrior',a.date().isoformat(),a.strftime('%H:%M'),b.strftime('%H:%M'),typ,name])
    return rows

def fly_dates(doc):
    rows=[]
    for el in doc.xpath('//div[@class="popoverdata"][@title]'):
        d=datetime.strptime(el.get('title'),'%b %d %Y').date()
        if TODAY<=d<=TODAY+timedelta(days=35):
            for item in el.xpath('.//div[contains(@class,"sessdiv")]'):
                for m in RANGE.finditer(clean(item.text_content())):
                    rows.append([FLYNN,d.isoformat(),clock(m[1]),clock(m[2]),'coach','Hockey Lesson Walk-On'])
    return rows

def flynn():
    rows=[]
    for m in (TODAY,(TODAY.replace(day=28)+timedelta(days=5)).replace(day=1)):
        rows+=fly_dates(fetch(FLY_URL+f'&month={m.month}&year={m.year}'))
    return rows

def fmc_dates(key,groups):
    # The agenda includes the weeks straddling each end of the month.
    first=TODAY.replace(day=1)
    first-=timedelta(days=(first.weekday()+1)%7)
    dates=[first+timedelta(days=i) for i in range(42)]
    rows=[]
    for header,items in groups:
        match=re.match(r'(\d{1,2})\s*([a-z]+)',clean(header),re.I)
        if not match: continue
        day=next((d for d in dates if d.day==int(match[1]) and d.strftime('%A').lower()==match[2].lower()),None)
        if not day or day<TODAY: continue
        for item in items:
            title=clean(item)
            m=RANGE.search(title)
            if not m or 'public skating' not in title.lower() or re.search('cancel|closed|private',title,re.I):continue
            name='Senior Public Skating' if 'senior' in title.lower() else 'Public Skating'
            rows.append([key,day.isoformat(),clock(m[1]),clock(m[2]),'skate',name])
    return rows

RAY='ma-raynham-raynham-iceplex'
RAY_URL='https://fmcicesports.com/rink/raynham-iceplex/'

def raynham_paused():
    try:
        body=clean(' '.join(fetch(RAY_URL).xpath('//body//text()[not(ancestor::script or ancestor::style)]')))
        return 'public skating is not currently offered in raynham' in body.lower()
    except Exception as exc:
        print('Raynham facility check unavailable',type(exc).__name__)
        return False

async def fmc_fetch(sources):
    import asyncio
    from playwright.async_api import async_playwright, TimeoutError as CalendarTimeout
    results={}
    async with async_playwright() as p:
        browser=await p.chromium.launch()
        ctx=await browser.new_context(timezone_id='America/New_York')
        sem=asyncio.Semaphore(4)
        async def one(key,url,retry=False):
            async with sem:
                page=await ctx.new_page()
                try:
                    await page.goto(url,wait_until='domcontentloaded',timeout=40000)
                    mode=page.locator('select').filter(has_text='Agenda - Month').first
                    await mode.wait_for(state='attached',timeout=20000)
                    # Let the initial week finish loading before switching to the monthly agenda.
                    try: await page.wait_for_load_state('networkidle',timeout=6000)
                    except CalendarTimeout: pass
                    await mode.select_option(label='Agenda - Month',timeout=10000)
                    sunday=TODAY-timedelta(days=(TODAY.weekday()+1)%7)
                    week=[(sunday+timedelta(days=i)).day for i in range(7)]
                    try:
                        await page.wait_for_function('week=>Array.from(document.querySelectorAll(".hx_eventContainer")).some(e=>{const day=parseInt(e.parentElement.innerText,10);return day && !week.includes(day)})',arg=week,timeout=7000)
                    except CalendarTimeout: pass  # Some rinks only post a few dates.
                    await page.locator('.hx_agendaItem').first.wait_for(timeout=30000 if retry else 12000)
                    await page.get_by_role('progressbar').first.wait_for(state='hidden',timeout=30000 if retry else 15000)
                    groups=await page.locator('.hx_eventContainer').evaluate_all("""els=>els.map(e=>[e.parentElement.innerText.split('\\n').slice(0,2).join(' '),Array.from(e.querySelectorAll('.hx_agendaItem'),i=>i.innerText)])""")
                    results[key]=fmc_dates(key,groups)
                except Exception as e: print('Calendar unavailable',key,type(e).__name__,str(e).splitlines()[0][:120])
                finally: await page.close()
        await asyncio.gather(*(one(k,u) for k,u in sources.items()))
        # Retry slow or empty calendars on fresh pages, with less contention.
        sem=asyncio.Semaphore(2)
        await asyncio.gather(*(one(k,u,True) for k,u in sources.items() if not results.get(k)))
        await browser.close()
    return results

def run():
    feed=json.loads(OUT.read_text().split('=',1)[1].strip().rstrip(';'))
    feed['issues']=[]
    today=TODAY.isoformat()
    old=[e for e in feed['events'] if e[1]>=today]
    import asyncio
    slugs={'ma-taunton-aleixo-arena': 'taunton', 'ma-everett-allied-veterans-memorial-rink': 'everett', 'ma-plymouth-armstrong-arena': 'plymouth', 'ma-brockton-asiaf-arena': 'brockton', 'ma-hopedale-blackstone-valley-iceplex': 'hopedale', 'ma-worcester-buffone-arena': 'worcester', 'ma-burlington-burlington-ice-palace': 'burlington', 'ma-greenfield-collins-moylan-arena': 'greenfield', 'ma-lynn-connery-skating-rink': 'lynn', 'ma-revere-cronin-memorial-rink': 'revere', 'ma-fall-river-driscoll-skating-arena': 'fallriver', 'ma-holyoke-fitzpatrick-arena': 'holyoke', 'ma-gardner-gardner-veterans-arena': 'gardner', 'ma-newburyport-henry-graf-jr-memorial-rink': 'newburyport', 'ma-new-bedford-hetland-arena': 'newbedford', 'ma-auburn-horgan-arena': 'auburn', 'ma-west-roxbury-jim-roche-community-arena': 'westroxbury', 'ma-marlborough-navin-arena': 'marlboro', 'ma-franklin-pirelli-veterans-memorial-skating-rink': 'franklin', 'ma-east-boston-porrazzo-memorial-rink': 'eastboston', 'ma-raynham-raynham-iceplex': 'raynham', 'ma-cambridge-simoni-memorial-arena': 'cambridge', 'ma-springfield-smead-ice-arena': 'springfield', 'ma-fitchburg-wallace-civic-center': 'fitchburg', 'ma-natick-william-chase-arena': 'natick', 'somerville': 'somervilleveterans'}
    fmc={k:HALIX+v for k,v in slugs.items()}
    feed['sources']={**fmc,FLYNN:FLY_URL,'warrior':WAR_URL}
    feed['unavailable']={}
    if raynham_paused():
        del fmc[RAY]
        feed['sources'][RAY]=RAY_URL
        feed['unavailable'][RAY]='No public skating currently offered. Call first.'
        feed['checked'][RAY]=today
        feed['through'].pop(RAY,None)
        old=[e for e in old if e[0]!=RAY]
    try: calendars=asyncio.run(fmc_fetch(fmc))
    except Exception as exc:
        calendars={}
        print('FMC unavailable',type(exc).__name__)
    for key in [*URLS,CONCORD,'burbank',FLYNN,'warrior',*fmc]:
        try:
            if key=='burbank':
                wk=[]
                for path,typ in [('public-skating','skate'),('stick-practice','stick')]:
                    wk+=reading(fetch('https://www.burbankicearena.com/'+path),typ)
                feed['reading']=wk
                print(key,len(wk),'weekly slots')
            else:
                if key in fmc: rows=calendars.get(key,[])
                elif key==FLYNN: rows=flynn()
                elif key=='warrior': rows=warrior(fetch(WAR_URL))
                else: rows=concord() if key==CONCORD else municipal(key,fetch(URLS[key]))
                if not rows or any(r[2]>=r[3] for r in rows): raise ValueError('Missing or invalid session range')
                end=max(r[1] for r in rows)
                if key==CONCORD:
                    # Replace the whole window, including newly cancelled final dates.
                    end=(TODAY+timedelta(days=CONCORD_DAYS)).isoformat()
                    for typ in ('skate','stick'):
                        latest=max(r[1] for r in rows if r[4]==typ)
                        if latest<end:
                            print('::warning::Concord',typ,'last listed',latest,'requested through',end)
                        for first in concord_months(TODAY, date.fromisoformat(end)):
                            prefix=first.strftime('%Y-%m-')
                            previous=sum(e[0]==key and e[4]==typ and e[1].startswith(prefix) and e[1]<=end for e in old)
                            current=sum(r[4]==typ and r[1].startswith(prefix) for r in rows)
                            if previous>=3 and current<previous*0.45:
                                raise ValueError('Unexpected Concord drop for '+typ+' '+prefix)
                retained=[e for e in old if e[0]==key and e[1]<=end]
                if len(retained)>6 and len(rows)<len(retained)*0.45: raise ValueError('Unexpected drop in coverage')
                old=[e for e in old if e[0]!=key or e[1]>end]+rows
                feed['through'][key]=max(e[1] for e in old if e[0]==key)
                print(key,len(rows),'dated sessions')
            feed['checked'][key]=today
        except Exception as exc:
            feed['issues'].append(key)
            print('::warning::Kept previous data for',key,type(exc).__name__,str(exc).splitlines()[0][:100])
    feed['events']=sorted({tuple(e[:5]):e for e in old}.values())
    feed['run']=today
    OUT.write_text('const FEED = '+json.dumps(feed,ensure_ascii=False,indent=1)+';\n')
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as f:
            print('Calendar checks on',today,'— skipped or stale:',', '.join(feed['issues']) or 'none',file=f)
if __name__=='__main__': run()
