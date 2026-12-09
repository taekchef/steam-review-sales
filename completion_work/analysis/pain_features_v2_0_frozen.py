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

VERSION = 'pain_dictionary_v2.0'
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

COMPILED = {cat: [(key,re.compile(pattern,re.I)) for key,pattern in rules.items()] for cat,rules in [('tech',TECH),('content',CONTENT)]}

def code_text(text):
    t=normalize(text)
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
