"""공공데이터포털(apis.data.go.kr) 응답 공통 처리.

정상 응답:  {"response": {"header": {"resultCode": "00", ...}, "body": {"items": {"item": [...]}, "totalCount": N}}}
인증 오류:  {"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"errMsg": ..., "returnReasonCode": ...}}} (XML일 때도 있다)
"""

from __future__ import annotations


def items(body: dict) -> list[dict]:
    """body에서 레코드 목록을 꺼낸다. 결과가 없으면 items가 빈 문자열, 한 건이면 item이 dict로 온다."""
    found = body.get("items") or {}
    item = found.get("item", []) if isinstance(found, dict) else []
    return item if isinstance(item, list) else [item]


def gateway_error(data: dict) -> str | None:
    """포털 게이트웨이 오류(미등록 키, 호출 한도 초과 등)면 메시지를, 아니면 None을 돌려준다."""
    header = (data.get("OpenAPI_ServiceResponse") or {}).get("cmmMsgHeader")
    if header is None:
        return None
    return f"{header.get('returnReasonCode')} {header.get('errMsg')} ({header.get('returnAuthMsg', '')})"
