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

def parse_grid(frame,typ):
    month=frame.locator('.cl-header__title').first.inner_text().strip()
    if month.lower()!=TODAY.strftime('%B %Y').lower():
        raise ValueError('Calendar month unavailable')
    grid=frame.locator('.cl-view-month__day:not(.cl-is-outofrange)').evaluate_all("""cells=>cells.map(c=>[
        c.querySelector('.cl-view-month__day__header__date').textContent.trim(),
        [...c.querySelectorAll('.cl-view-month__day__event')].map(e=>[
            e.querySelector('.cl-view-month__day__event__time').textContent.trim(),
            e.querySelector('.cl-view-month__day__event__text').textContent.trim()
        ])
    ])""")
    if len(grid)!=calendar.monthrange(TODAY.year,TODAY.month)[1]:
        raise ValueError('Incomplete Concord month')
    result=[]
    for d,events in grid:
        day=TODAY.replace(day=int(d))
        if day<TODAY: continue
        for start,text in events:
            m=re.match(r'to\s*'+CLOCK,text,re.I)
            if not m or re.search('cancel|closed',text,re.I): continue
            label='Public Skating · Rink 1' if typ=='skate' else 'All-ages Stick Time · Rink 2'
            if 'enter through rink 1' in text.lower(): label+=' · Enter through Rink 1'
            result.append([CONCORD,day.isoformat(),clock(start),clock(m[1]),typ,label])
    return result

def concord():
    from playwright.sync_api import sync_playwright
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
            frame.get_by_text(re.compile(r'to\s+\d+:\d+',re.I)).first.wait_for(timeout=20000)
            rows=parse_grid(frame,typ)
            if not rows: raise ValueError('No future Concord sessions for '+typ)
            result+=rows
        b.close()
    return result

def run():
    feed=json.loads(OUT.read_text().split('=',1)[1].strip().rstrip(';'))
    feed['issues']=[]
    today=TODAY.isoformat()
    old=[e for e in feed['events'] if e[1]>=today]
    for key in [*URLS,CONCORD,'burbank']:
        try:
            if key=='burbank':
                wk=[]
                for path,typ in [('public-skating','skate'),('stick-practice','stick')]:
                    wk+=reading(fetch('https://www.burbankicearena.com/'+path),typ)
                feed['reading']=wk
                print(key,len(wk),'weekly slots')
            else:
                rows=concord() if key==CONCORD else municipal(key,fetch(URLS[key]))
                if not rows or any(r[2]>=r[3] for r in rows): raise ValueError('Missing or invalid session range')
                end=max(r[1] for r in rows)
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
