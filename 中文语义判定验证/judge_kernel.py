# -*- coding: utf-8 -*-
"""中文语义判定内核（阶段0 验证B / 阶段1 lib/judge.py 同源底稿）

对外接口（与阶段0_验证项目方案.md 一致）：
    SemanticJudge.judge_by_meaning(text, candidates) -> 命中的候选标签（必出结果）
    SemanticJudge.translate_en_to_zh(text)           -> 中文译文（失败返回 ''）

判定流程：
    1) 文本规整
    2) 快路径：候选名称原文出现在文本中 -> 直接命中（免 LLM）
    3) LLM 判定（S1 单调用选择型提示词），返回值校验必须命中候选之一
    4) 无效/None/异常 -> 重试 1 次
    5) 仍失败 -> 返回固定默认候选（构造时传入，默认为第一个候选），必出结果

凭据：参数 > 环境变量 > 设备本地 credentials.py > 代码常量（留空）。
凭据为占位符（username/password）时判定为不可用，启动即报错提醒。

本模块仅依赖 voice_api（设备端编译 .so），不依赖 pygame/cv2，
可在设备上以纯命令行方式运行批量验证。
"""

import os
import sys
import re
import time

# 设备官方库位置补充（SSH 直接启动时 PYTHONPATH 可能未生效；不存在时无副作用）
_LIB_DIR = '/home/cxdz/jupyter/lib'
if os.path.isdir(_LIB_DIR) and _LIB_DIR not in sys.path:
    sys.path.append(_LIB_DIR)

try:
    from voice_api import VoiceAPI
    _VOICE_LIB_OK = True
except Exception:
    VoiceAPI = None
    _VOICE_LIB_OK = False

VOICE_API_URL = "http://www.haohaodada.com/project/voiceAI/ApiZNBW.php"

# 凭据读取优先级：构造参数 > 环境变量 > 设备本地的 credentials.py > 本文件常量
# 本文件常量与仓库同步副本一律留空；凭据只保存在设备副本 credentials.py 中
USERNAME = ''
PASSWORD = ''

# 占位符凭据黑名单（沿用 2026-11-19 事故教训：部署前必须检查）
_PLACEHOLDER_CREDS = ('username', 'password', '用户名', '密码', '')

# S1 单调用选择型提示词模板（验证 B 待定案项）
JUDGE_PROMPT_TEMPLATE = (
    "你是语义判断助手。给你一段待判断文本和若干候选类别，每个候选类别附有一段参考描述。"
    "请判断待判断文本的语义与哪个候选类别的参考描述最接近，只输出该候选类别的名称（必须与候选名称原文完全一致），"
    "不要输出任何解释、引号或标点。即使都不完全匹配，也必须输出最接近的一个候选类别名称。\n\n"
    "待判断文本：{text}\n\n"
    "候选类别：\n{candidates_block}\n\n"
    "只输出一个候选类别名称："
)

# 已实测可用的英译中提示词（阶段0 技术前提）
TRANSLATE_PROMPT = '把下面这句英文翻译成中文，只输出中文译文，不要解释和引号：'


def _load_credentials():
    """从设备本地 credentials.py 读取凭据（该文件不属于仓库，重新部署不会被覆盖）"""
    try:
        import credentials
        return (getattr(credentials, 'USERNAME', '') or '',
                getattr(credentials, 'PASSWORD', '') or '')
    except Exception:
        return '', ''


def normalize_text(text):
    """规整：去全部空白、去首尾标点引号；大写转小写（英译中残留场景兜底）"""
    if not text:
        return ''
    t = re.sub(r'\s+', '', text)
    t = t.strip('，。！？、；："" \'"「」,.!?;:')
    return t.lower()


def _strip_noise(res):
    """剥离 LLM 返回中的引号、句号、编号前缀、常见前后缀噪声"""
    if not res:
        return ''
    t = res.strip()
    t = re.sub(r'^[\d]+[.、．:：\)\)）]\s*', '', t)          # "1. " "2、" 编号
    t = re.sub(r'^(答案|输出|候选|类别|名称|判断)[:：\s]*', '', t)
    t = t.strip('，。！？、；："" \'"「」,.!?;:')
    return t


def _parse_answer(res, labels):
    """把 LLM 返回解析为候选标签之一；解析不出返回 None。
    匹配顺序：精确一致 > 返回包含标签 > 标签包含返回 > 序号映射。"""
    t = _strip_noise(res)
    if not t:
        return None
    # 1) 精确一致（规整后）
    tn = normalize_text(t)
    for lb in labels:
        if normalize_text(lb) == tn:
            return lb
    # 2) 返回值中包含某个候选标签（长返回截断场景）；简称/子串一律不认，防误报
    for lb in labels:
        if lb in t:
            return lb
    # 4) 纯序号回答
    m = re.match(r'^(\d+)$', tn)
    if m:
        idx = int(m.group(1)) - 1
        if 0 <= idx < len(labels):
            return labels[idx]
    return None


class SemanticJudge(object):
    """中文语义判定内核。所有判定方法保证必出结果。"""

    def __init__(self, username=None, password=None, default_label=None):
        cred_user, cred_pwd = _load_credentials()
        self.username = username or os.environ.get('VOICE_USERNAME') or cred_user or USERNAME
        self.password = password or os.environ.get('VOICE_PASSWORD') or cred_pwd or PASSWORD
        self._api = None
        self._token_ok = False
        self.last_error = ''
        self.fallback_count = 0   # 兜底触发次数（供验证报告统计）
        self.default_label = default_label
        if not _VOICE_LIB_OK:
            self.last_error = 'voice_api 库不可用（须在设备端运行）'
            return
        if self.username.lower() in _PLACEHOLDER_CREDS or self.password.lower() in _PLACEHOLDER_CREDS:
            self.last_error = ('凭据为空或占位符：请在设备本程序目录创建 credentials.py'
                               '（USERNAME / PASSWORD 两个常量），不要把凭据写进源码')
            return
        try:
            self._api = VoiceAPI(VOICE_API_URL)
        except Exception as e:
            self.last_error = 'VoiceAPI 初始化失败: %s' % e
            self._api = None
            return
        self._relogin()

    # ---------- 认证 ----------

    def _relogin(self):
        """重新获取 token（401 过期 / 首次登录共用）。成功 True。"""
        try:
            r = self._api.get_token(self.username, self.password)
            # 实测返回结构：成功 ('<token>', '<用户名>')；失败 (None, None)——
            # 元组恒为真，必须取首元素（token 本体）判空，不能用 bool(r)
            token = r[0] if isinstance(r, (tuple, list)) and len(r) > 0 else r
            self._token_ok = bool(token)
            if not self._token_ok:
                self.last_error = 'get_token 认证失败（返回 %r）' % (r,)
        except Exception as e:
            self._token_ok = False
            self.last_error = 'get_token 异常: %s' % e
        return self._token_ok

    def is_available(self):
        return self._api is not None and self._token_ok

    # ---------- LLM 底层 ----------

    def _llm_once(self, prompt):
        """单次 llm_chat，None 判空 + 空串处理；401/空返回时重登一次再试一次。"""
        if not self.is_available():
            return None
        res = None
        try:
            res = self._api.llm_chat(prompt)
        except Exception as e:
            self.last_error = 'llm_chat 异常: %s' % e
            res = None
        if not res:
            # 未登录/401/空返回：重登一次再试一次
            if self._relogin():
                try:
                    res = self._api.llm_chat(prompt)
                except Exception as e:
                    self.last_error = 'llm_chat 重试异常: %s' % e
                    res = None
        return res if res else None

    def _llm_valid(self, prompt, labels, max_attempts=2):
        """调用 LLM 并解析为候选之一；最多 max_attempts 次；均失败返回 None。"""
        for i in range(max_attempts):
            res = self._llm_once(prompt)
            if res:
                label = _parse_answer(res, labels)
                if label:
                    return label, res
                self.last_error = 'LLM 返回无法解析为候选: %r' % res[:80]
            # 第 1 次失败后重登再战（401 场景）
            if i == 0 and not self._token_ok:
                self._relogin()
        return None, (res or '')

    # ---------- 对外接口 ----------

    def judge_by_meaning(self, text, candidates):
        """text: 中文文本；candidates: dict {标签: 参考描述话术}。
        返回命中的候选标签之一，必出结果（兜底返回 default_label）。"""
        labels = list(candidates.keys())
        if not labels:
            raise ValueError('candidates 不能为空')
        default = self.default_label if self.default_label in labels else labels[0]
        t = normalize_text(text)
        if not t:
            self.fallback_count += 1
            return default

        # 快路径：候选名称原文出现在文本中（免 LLM，确定性 100%）
        for lb in labels:
            if lb in text or lb in t:
                return lb

        if not self.is_available():
            self.fallback_count += 1
            return default

        # S1 单调用选择型
        block_lines = []
        for i, lb in enumerate(labels, 1):
            block_lines.append('%d. %s：%s' % (i, lb, str(candidates[lb]).strip()))
        prompt = JUDGE_PROMPT_TEMPLATE.format(
            text=str(text).strip(),
            candidates_block='\n'.join(block_lines),
        )
        t0 = time.time()
        label, raw = self._llm_valid(prompt, labels)
        self.last_latency = time.time() - t0
        if label:
            return label

        # 兜底：必出结果
        self.fallback_count += 1
        return default

    def translate_en_to_zh(self, text):
        """英文 -> 中文。成功返回译文，失败返回 ''（不抛异常）。"""
        if not text or not str(text).strip():
            return ''
        if not self.is_available():
            return ''
        prompt = TRANSLATE_PROMPT + str(text).strip()
        res = self._llm_once(prompt)
        if not res:
            return ''
        t = _strip_noise(res)
        return t
