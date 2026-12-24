#!/usr/bin/env python3
"""Versioned, transparent weak labels for negative review pain points.

No model target, sales value, game popularity, or future test metric is used.
This is dictionary coding, not human annotation or a historical snapshot.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import unicodedata

VERSION = 'pain_dictionary_v3.0'
TECH = {
    'crash_freeze': r'\b(?:crash(?:es|ed|ing)?|freez(?:e|es|ing)|froze|frozen|softlock(?:ed|s)?|hardlock(?:ed|s)?)\b|崩溃|崩潰|闪退|閃退|死机|死機|卡死',
    'bugs_glitches': r'\b(?:bugs?|buggy|glitch(?:es|y|ing)?|broken|unplayable)\b|\bgame[- ]breaking\b|漏洞|恶性\s*bug|惡性\s*bug|穿模|无法游玩|無法遊玩|玩不了',
    'frame_stutter_lag': r'\b(?:stutter(?:s|ing)?|lag(?:s|gy|ging)?|frame\s*drops?|fps\s*drops?)\b|\b(?:low|poor|bad|terrible|unstable)\s+(?:fps|frame\s*rate)\b|掉帧|掉幀|帧数低|幀數低|卡顿|卡頓|延迟高|延遲高',
    'optimization_performance': r'\b(?:unoptimi[sz]ed|poorly\s+optimi[sz]ed|optimi[sz]ation\s+(?:issues?|problems?)|performance\s+(?:issues?|problems?))\b|\b(?:bad|poor|terrible|horrible)\s+(?:performance|optimi[sz]ation)\b|优化差|優化差|优化问题|優化問題|负优化|負優化|优化稀烂|優化稀爛',
    'load_launch_failure': r'\b(?:won.t|cannot|can.t|doesn.t|failed?\s+to|unable\s+to)\s+(?:start|launch|load|boot|run|connect)\b|\b(?:infinite|endless)\s+loading\b|打不开|打不開|启动不了|啟動不了|无法启动|無法啟動|进不去|進不去|加载失败|加載失敗|无限加载|無限加載',
    'save_failure': r'\b(?:lost|corrupt(?:ed)?|deleted?|broken)\s+(?:my\s+|all\s+)?(?:save|progress)|\b(?:save|saving)\s+(?:bug|issue|error|doesn.t\s+work|not\s+working|corrupt)\b|坏档|壞檔|存档丢失|存檔丟失|不能存档|不能存檔|存档损坏|存檔損壞',
    'network_defect': r'\b(?:disconnect(?:s|ed|ing)?|connection\s+(?:error|issue|lost)|server\s+(?:error|crash|lag|issues?|problems?))\b|断线|斷線|掉线|掉線|连接失败|連接失敗|服务器问题|伺服器問題',
    'input_defect': r'\b(?:controls?|controller|keyboard|mouse|keybinds?)\s+(?:don.t\s+work|doesn.t\s+work|not\s+working|broken|buggy|unresponsive)\b|\binput\s+(?:lag|delay)\b|按键失灵|按鍵失靈|键位错误|鍵位錯誤|手柄不支持|手柄不支援|鼠标漂移|滑鼠漂移',
    'render_audio_defect': r'\b(?:texture\s+(?:bugs?|glitches?|missing)|screen\s+tearing|audio\s+(?:bugs?|glitches?|cutting)|sound\s+(?:doesn.t\s+work|not\s+working))\b|黑屏|花屏|贴图错误|貼圖錯誤|音频错误|音訊錯誤|声音消失|聲音消失',
}
CONTENT = {
    'boring_repetitive': r'\b(?:boring|bored|tedious|repetitive|monotonous|uninspired)\b|无聊|無聊|枯燥|乏味|单调|單調|重复劳动|重複勞動|同质化|同質化',
    'grindy': r'\b(?:grindy|grindfest|grinding|grind\s+heavy|too\s+much\s+grind)\b|太肝|肝得|肝度|刷刷刷|刷得|刷到吐|强制刷|強制刷',
    'short_lacking_content': r'\b(?:too\s+short|very\s+short|lack(?:s|ing)?\s+(?:of\s+)?content|not\s+enough\s+content|little\s+content|barely\s+any\s+content|content\s+(?:is\s+)?lacking)\b|内容少|內容少|内容太少|內容太少|内容不足|內容不足|流程短|流程太短|流程很短|没内容|沒內容',
    'poor_story_writing': r'\b(?:bad|poor|awful|terrible|weak|dull|boring|bland|shallow|mediocre)\s+(?:story|plot|writing|dialogue|characters?|narrative)\b|\b(?:story|plot|writing|dialogue|characters?|narrative)\s+(?:is|are|was|feels?)\s+(?:bad|poor|awful|terrible|weak|dull|boring|bland|shallow|mediocre)\b|剧情差|劇情差|剧情烂|劇情爛|剧情无聊|劇情無聊|剧情很烂|劇情很爛|剧情薄弱|劇情薄弱|剧情老套|劇情老套|故事无聊|故事無聊|文笔差|文筆差|人物扁平',
    'balance_difficulty': r'\b(?:unbalanced|imbalanced|unfair|bullet\s*sponges?|bad\s+balance|poor\s+balance|too\s+(?:easy|hard)|difficulty\s+spikes?)\b|平衡差|不平衡|失衡|数值崩坏|數值崩壞|难度不合理|難度不合理|难度太高|難度太高|难度太低|難度太低|太简单|太簡單',
    'poor_gameplay_design': r'\b(?:bad|poor|awful|terrible|shallow|clunky|boring|repetitive)\s+(?:gameplay|combat|design|mechanics?|level\s+design|puzzles?)\b|\b(?:gameplay|combat|mechanics?)\s+(?:is|are|feels?)\s+(?:bad|poor|shallow|clunky|boring|repetitive)\b|玩法单一|玩法單一|玩法无聊|玩法無聊|玩法枯燥|玩法差|关卡设计差|關卡設計差|设计不合理|設計不合理|战斗无聊|戰鬥無聊',
    'progression_pacing': r'\b(?:poor|bad|terrible|slow)\s+pacing\b|\b(?:no|lack(?:ing)?)\s+(?:of\s+)?(?:depth|variety|replayability)\b|\b(?:padding|padded\s+out|fetch\s+quests?)\b|缺乏深度|没有深度|沒有深度|缺乏变化|缺乏變化|毫无变化|毫無變化|节奏拖沓|節奏拖沓|拖时间|拖時間',
    'unfinished_abandoned': r'\b(?:unfinished|incomplete|abandoned|asset\s*flip|cash\s*grab)\b|半成品|未完成|内容残缺|內容殘缺|换皮|換皮|粗制滥造|粗製濫造',
}
NEGATED_PREFIX = re.compile(r'(?:\b(?:no|without|zero|never)\s+(?:any\s+|major\s+|serious\s+)?|\b(?:not|isn.t|wasn.t)\s+(?:at\s+all\s+|particularly\s+)?|没有|沒有|并不|並不|不再|不存在)\s*$',re.I)

def normalize(text):
    return unicodedata.normalize('NFKC',str(text or '')).lower().replace('’',"'")

# v2.1: systematic symptom/complaint context expansion after the 60-review
# development audit. This sample is no longer an independent validation set.
TECH['crash_freeze'] = TECH['crash_freeze'].replace('|卡死','|(?:游戏|遊戲|画面|畫面|程序)卡死')
TECH.update({
    'login_save_controller_failure': r'\b(?:cannot|can.t|cant|couldn.t|couldnt|won.t|wont|doesn.t|doesnt|do\s+not|does\s+not|not\s+able\s+to)\s+(?:seem\s+to\s+)?(?:log\s*in|save|play|work|start|launch)\b|\b(?:controller|controllers|keyboard|mouse).{0,30}(?:not|doesnt|doesn.t|wont|won.t).{0,20}(?:work|recogni[sz]ed)\b',
    'network_stuck': r'\b(?:stuck|loop|cannot|can.t).{0,65}\b(?:servers?|communicating|connecting)\b|\b(?:terrible|horrible|broken)\s+servers?\b|\bservers?\s+(?:are\s+)?(?:down|broken|unavailable)\b',
    'missing_audio': r'\b(?:no|without|don.t\s+have|do\s+not\s+have)\s+(?:any\s+|even\s+)?(?:sound|audio)(?:\s+effects?)?\b|\b(?:sound|audio)\s+(?:is\s+)?missing\b',
    'slow_loading_render': r'\btexture\s+pop[- ]?in\b|\b(?:slow|long|endless|constant)\s+load(?:ing|s)?\b|\b(?:gpu|cpu).{0,35}(?:100\s*%|overheat|overload)|\bbitcoin\s+miner\b|不停.{0,12}读条|一直.{0,12}读条|读条.{0,15}(?:多|烦|慢)|讀條.{0,15}(?:多|煩|慢)|撕裂感|奇怪的碰撞|碰撞.{0,10}(?:异常|異常|错误|錯誤)',
    'performance_complaint': r'\bperformance\b.{0,40}\b(?:failure|bad|poor|terrible|horrible|not\s+happy|unacceptable)\b|\b(?:bad|poor|terrible|horrible|unacceptable)\b.{0,25}\bperformance\b',
})
domain_en = r'(?:gameplay|combat|mechanics?|design|story|plot|writing|dialogue|characters?|quests?|missions?|levels?|weapons?|formula|humou?r|pacing|progression|animations?|graphics|recoil|gunplay|multiplayer|narrative|difficulty|ranking|translation|voice\s+actors?)'
complaint_en = r'(?:bad|poor(?:ly)?|awful|terrible|horrible|weak|dull|boring|bland|shallow|mediocre|clunky|cringe|lazy|laziest|lacking|lack\s+of|not\s+enough|limited|frustrating|useless|worst|unfun|unpolished|stale|repetiti(?:ve|ous)|too\s+(?:slow|simple|quick|fast|hard|easy|few)|isn.t\s+(?:super\s+)?smooth|issues?|problems?|doesn.t\s+work|makes?\s+no\s+sense)'
CONTENT['contextual_design_complaint'] = rf'\b{complaint_en}\b[^.!?;\n]{{0,65}}\b{domain_en}\b|\b{domain_en}\b[^.!?;\n]{{0,65}}\b{complaint_en}\b'
CONTENT['restricted_feature_content'] = r'\b(?:no|missing|lack(?:s|ing)?|limited)\s+(?:in[- ]game\s+)?(?:frame\s+data|characters?|character\s+(?:selection|customi[sz]ation)|content|levels?|weapons?)\b|\b(?:gender[- ]locked|too\s+low\s+hp|no\s+level\s+cap|too\s+simple|too\s+slow|extremely\s+simple)\b'
domain_zh = r'(?:剧情|劇情|故事|角色|主线|主線|支线|支線|玩法|战斗|戰鬥|操作|锁定|鎖定|武器|设定|設定|数值|數值|难度|難度|节奏|節奏|配音|内容|內容|音乐|音樂|bgm|敌人|敵人|关卡|關卡|招架|处决|處決)'
complaint_zh = r'(?:不合理|反人类|反人類|垃圾|恶心|噁心|混乱|混亂|枯燥|无聊|無聊|单一|單一|单调|單調|重复|重複|崩塌|崩坏|崩壞|失衡|过高|過高|过低|過低|太高|太低|太短|太少|只有|不能|无法|無法|没有|沒有|没了|沒了|不好|很差|很烂|很爛|很慢|僵硬|出戏|出戲|屎一样|屎一樣|搞人|复读机|複讀機)'
CONTENT['contextual_chinese_design_complaint'] = rf'{domain_zh}[^。！？；\n]{{0,35}}{complaint_zh}|{complaint_zh}[^。！？；\n]{{0,35}}{domain_zh}'
# Final v3 revision. The first two 60-review sets are development/diagnostic
# material; a third held-out set, sampled after this code freeze, is final QA.
TECH['bugs_glitches'] = TECH['bugs_glitches'].replace('bugs?|buggy','bugs?|buggy|bugged')
TECH.update({
    'explicit_technical_symptoms': r'\btechnical\s+(?:issues?|problems?|faults?)\b|\bhit\s*box(?:es)?\b.{0,35}\b(?:wonky|broken|wrong|inaccurate|unreliable)\b|\bclip(?:s|ped|ping)?\s+through\b|\b(?:texture|textures)\s+popping\b|\bartifacting\b',
    'join_and_audio_failure': r'\b(?:impossible|unable|can.t|cant|cannot)\s+to\s+join\b|\b(?:don.t|dont|doesn.t|doesnt)\s+(?:even\s+)?have\s+(?:any\s+)?(?:sound|audio)(?:\s+effects)?\b',
    'chinese_performance_complaint': r'优化感人|優化感人|优化.{0,4}(?:差|烂|爛|渣|垃圾)|優化.{0,4}(?:差|爛|渣|垃圾)|(?:帧数|幀數|帧率|幀率).{0,10}(?:低|不稳|不穩)|(?:卡顿|卡頓|闪退|閃退|蓝屏|藍屏)|内存泄漏|記憶體洩漏',
})
domain_en_v3 = r'(?:'+domain_en[3:-1]+r'|controls?|ui|interface|tutorial|minions?|narrator|enemies|enemy|ai|modes?|maps?|factions?|customi[sz]ation|depth|variety|choices?|world|units?|skill\s+trees?|tech\s+trees?|art\s*style|creature\s+design)'
complaint_en_v3 = r'(?:'+complaint_en[3:-1]+r'|crappy|garbage|annoying|disappoint(?:ing|ed|ment)?|unsatisf(?:ying|actory)|unsatisf(?:ied)?|not\s+happy|not\s+fun|worthless|uninspired|wonky|overpowered|underpowered|difficult|overly\s+complex|needlessly\s+complex|confusing|no\s+chance|don.t\s+like|do\s+not\s+like|not\s+like|bare\s+bones|lackluster|lacklustre)'
CONTENT['contextual_design_complaint_v3'] = rf'\b{complaint_en_v3}\b[^.!?;\n]{{0,100}}\b{domain_en_v3}\b|\b{domain_en_v3}\b[^.!?;\n]{{0,100}}\b{complaint_en_v3}\b'
CONTENT.update({
    'short_duration': r'\b(?:game|campaign|story|it|this)\b[^.!?;\n]{0,35}\b(?:short|too\s+brief)\b|\b(?:crashy|buggy|unfinished)\s*,\s*(?:buggy\s*,\s*)?short\b|\b(?:runs?|campaign|levels?)\b[^.!?;\n]{0,25}\bnot\s+long\s+enough\b|流程.{0,5}(?:短|少)|时长.{0,5}(?:短|少)|時長.{0,5}(?:短|少)',
    'missing_localization': r'\b(?:no|without|missing|lack(?:s|ing)?)\s+(?:a\s+)?(?:chinese|english|german|french|spanish|japanese|korean|translation|locali[sz]ation)(?:\s+(?:patch|translation|subtitles?))?\b|(?:没|没有|沒有|无|無|不出|缺少).{0,5}(?:中文|简中|簡中|繁中|汉化|漢化)|(?:中文|汉化|漢化).{0,8}(?:没了|沒了|没有|沒有|哪|呢)',
    'bad_localization': r'\b(?:translation|locali[sz]ation)\b.{0,45}\b(?:insult|awful|terrible|bad|poor|confusing|machine)\b|\b(?:bad|poor|awful|terrible)\b.{0,25}\b(?:translation|locali[sz]ation)\b|(?:翻译|翻譯|汉化|漢化).{0,8}(?:差|烂|爛|机翻|機翻|错误|錯誤)',
    'missing_modes_features': r'\b(?:no|missing|lack(?:s|ing)?|removed|taken\s+away|not\s+enough)\s+(?:a\s+|an\s+|any\s+|the\s+)?(?:arcade|story|co[- ]?op|survival|multiplayer|singleplayer|vs[- ]cpu|gameplay|content|features?|options?|customi[sz]ation|map|tutorial|mode)\b|\b(?:features?|options?|modes?)\b.{0,30}\b(?:removed|missing|taken\s+away|absent)\b|\bno\s+way\s+to\s+(?:control|de[- ]spawn|customi[sz]e|unsummon)\b',
    'depth_variety_novelty': r'\bnot\s+(?:a\s+)?(?:very\s+)?deep\b|\b(?:fewer|little|few)\s+(?:choices|features|options|weapons|levels|characters)\b|\b(?:doesn.t|doesnt|don.t|dont)\s+do\s+anything\s+new\b|\b(?:same|one)\s+level\b.{0,50}\b(?:loop|repeat)|\b(?:looping|loops|repeats)\b.{0,30}\bagain\b|\bno\s+(?:great\s+|real\s+)?variety\b|\b(?:far|much)\s+more\s+content\b|\b(?:only|just)\s+(?:building|a\s+collectathon)\b|\b(?:unskippable|repetetive)\b',
    'combat_rules_complaint': r'\b(?:shouldn.t|shouldnt)\s+have\s+to\b.{0,65}\b(?:shoot|hit|attack|fight)\b|\b(?:enemies|enemy|combat|fights?)\b.{0,40}\b(?:too\s+quick|too\s+slow|not\s+their\s+level|no\s+chance)\b|\b(?:weak|poor)\s+(?:gameplay\s+)?mechanics\b',
    'chinese_content_design_v3': r'(?:内容|內容|派系|地图|地圖).{0,6}(?:单纯|單純|简约|簡約|渺小|太少|少)|(?:画面|畫面|音效|配音).{0,6}(?:辣鸡|辣雞|差|烂|爛|嘈杂|嘈雜)|(?:反人类|反人類).{0,15}(?:操作|锁定|鎖定)|(?:玩法|核心|战斗|戰鬥).{0,20}(?:复读|複讀|重复|重複)|(?:boss|关卡|關卡|战斗|戰鬥).{0,25}(?:设计|設計).{0,12}(?:烂|爛|差|屎)|(?:数值|數值).{0,10}(?:崩|烂|爛|屎|失衡)',
})
COMPILED = {cat: [(key,re.compile(pattern,re.I|re.ASCII)) for key,pattern in rules.items()] for cat,rules in [('tech',TECH),('content',CONTENT)]}

def code_text(text):
    t=normalize(text)
    # Mask explicit praise/denial of problems before coding, preserving offsets.
    # A negative review can contain positive clauses; they are not pain evidence.
    for pattern in [r'\b(?:not|isn.t|wasn.t)\s+(?:a\s+|very\s+|that\s+)?(?:bad|boring|poor|awful|terrible|buggy)\b',
                    r'\b(?:no|without)\s+(?:major\s+|serious\s+|any\s+)?(?:bugs?|technical\s+issues?|technical\s+problems?|crashes|glitches)\b',
                    r'(?:没那么|沒那麼|并不|並不|不算)(?:无聊|無聊|差|烂|爛)']:
        t=re.sub(pattern,lambda m:' '*len(m.group(0)),t,flags=re.I|re.ASCII)
    out={}
    for category, rules in COMPILED.items():
        matches=[]
        for key,pattern in rules:
            for m in pattern.finditer(t):
                prefix=re.split(r'[.!?;。！？；\n]',t[max(0,m.start()-55):m.start()])[-1]
                # Negated symptom clauses do not count; 'no content' is itself a complaint.
                if key not in {'short_lacking_content','progression_pacing'} and NEGATED_PREFIX.search(prefix):
                    continue
                matches.append({'rule':key,'text':m.group(0),'start':m.start(),'end':m.end()})
        out[category+'_label']=bool(matches)
        out[category+'_hits']=matches
    return out

def truth(v):
    if isinstance(v,bool): return v
    return str(v).strip().lower() in {'true','1','1.0'}

def code_corpus(input_path:Path,output_dir:Path):
    output_dir.mkdir(parents=True,exist_ok=True)
    if input_path.suffix=='.jsonl':
        source=(json.loads(line) for line in input_path.open() if line.strip())
    else:
        source=csv.DictReader(input_path.open(encoding='utf-8-sig'))
    bygame={}; n_all=0; n_eligible=0
    outpath=output_dir/'pain_review_labels.jsonl'
    with outpath.open('w') as f:
        for r in source:
            n_all+=1
            if not truth(r.get('eligible_trilingual_unmodified')): continue
            # Frozen input eligibility independently recomputed in collector and audit.
            text=r.get('review_text','')
            labels=code_text(text)
            appid=int(r['app_id']); stats=bygame.setdefault(appid,{'app_id':appid,'pain_text_n':0,'pain_tech_n':0,'pain_content_n':0})
            stats['pain_text_n']+=1
            stats['pain_tech_n']+=int(labels['tech_label']); stats['pain_content_n']+=int(labels['content_label'])
            record={'app_id':appid,'recommendationid':str(r['recommendationid']),'language':r['language'],'text_sha256':hashlib.sha256(str(text).encode()).hexdigest(),'dictionary_version':VERSION,**labels}
            f.write(json.dumps(record,ensure_ascii=False)+'\n'); n_eligible+=1
    rows=[]
    for appid,row in sorted(bygame.items()):
        row.update(pain_tech_share=row['pain_tech_n']/row['pain_text_n'],pain_content_share=row['pain_content_n']/row['pain_text_n'],dictionary_version=VERSION)
        rows.append(row)
    fields=['app_id','pain_text_n','pain_tech_n','pain_content_n','pain_tech_share','pain_content_share','dictionary_version']
    with (output_dir/'pain_game_features.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)
    lexicon={'version':VERSION,'tech':TECH,'content':CONTENT,'negated_prefix':NEGATED_PREFIX.pattern,'kind':'transparent_regex_weak_labels_not_human_ground_truth'}
    (output_dir/'pain_dictionary_v2.json').write_text(json.dumps(lexicon,ensure_ascii=False,indent=2)+'\n')
    summary={'input':str(input_path),'input_sha256':hashlib.sha256(input_path.read_bytes()).hexdigest(),'all_records':n_all,'stable_trilingual_records':n_eligible,'games_with_eligible_text':len(rows),'dictionary_version':VERSION,'human_validated':False}
    (output_dir/'pain_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False))

if __name__=='__main__':
    a=argparse.ArgumentParser(); a.add_argument('--input',type=Path,required=True);a.add_argument('--output',type=Path,required=True);args=a.parse_args()
    code_corpus(args.input,args.output)
