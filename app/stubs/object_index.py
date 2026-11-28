"""关联对象 → SOP 实例的索引桩（对应 S3-SOP 的「按对象查实例」口径）。

真实系统里这层是 SOP 实例表上的 (object_type, object_id) 索引：一个会员企业可以有
多次入驻流程实例（续签、变更），查询要取最新那一次，所以索引里存的是实例 id 列表，
顺序即创建先后，取末位。

这里用一张静态字典代替索引表，只提供读取：没有任何登记、刷新、重建方法，
因为重建索引属于 SOP 引擎的职责，不属于助手工具。
"""
from __future__ import annotations

from typing import Dict, List, Optional

# object_ref（会员企业标识）→ 该对象的 SOP 实例 id，按创建先后排列
OBJECT_INDEX: Dict[str, List[str]] = {
    'company-c-1001': ['sop-inst-0001'],
    'company-c-2002': ['sop-inst-0002'],
}

OBJECT_TYPE_BY_PREFIX = {
    'company-': 'company_id',
    'site-': 'site_id',
}


def object_type(object_ref: str) -> Optional[str]:
    """从标识前缀推出对象类型，未识别的前缀返回 None。"""
    for prefix, kind in OBJECT_TYPE_BY_PREFIX.items():
        if object_ref.startswith(prefix):
            return kind
    return None


def instance_ids(object_ref: str) -> List[str]:
    """该对象名下的实例 id，按创建先后；未登记的对象返回空列表。"""
    return list(OBJECT_INDEX.get(object_ref, []))


def latest_instance_id(object_ref: str) -> Optional[str]:
    """取最新一次实例：索引末位；未登记返回 None（由调用方转成 not_found）。"""
    ids = instance_ids(object_ref)
    return ids[-1] if ids else None


def known_objects() -> List[str]:
    return sorted(OBJECT_INDEX)
