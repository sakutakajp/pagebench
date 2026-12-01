"""Exact output schema for a failed transport join. No arbitrary strings are copied."""
ENUMS = {
    'phase': ('PAIR', 'PRE_READ'),
    'status': ('UNOBSERVED', 'OK_200', 'OTHER'),
    'mime': ('UNOBSERVED', 'JS', 'OTHER'),
    'size': ('UNOBSERVED', 'INVALID', 'WITHIN_LIMIT', 'LARGE_DELIVERABLE', 'OVER_LIMIT'),
    'index': ('UNOBSERVED','INDEXED','NO_EDGE','INPUT','PARSER','INDEX_OUTPUT','STORAGE','DUPLICATE'),
    'completedSignal': ('UNOBSERVED', 'ABSENT', 'NOT_TRUE', 'TRUE'),
}
REQUIRED = {'eligible', 'priorOperation', 'priorRegistered'}
NULLABLE = {'encodedLength', 'roomAtReceipt', 'retainedAtReceipt', 'releaseSeen',
            'releaseHandle', 'ledgerReleased', 'claimHandle', 'distinctChild',
            'uniqueParent', 'networkReferer', 'fetchReferer'}


def safe_facts(packet):
    if not isinstance(packet, dict) or set(packet) != set(ENUMS) | REQUIRED | NULLABLE:
        return None
    if any(type(packet[k]) is not str or packet[k] not in values for k, values in ENUMS.items()):
        return None
    if any(type(packet[k]) is not bool for k in REQUIRED):
        return None
    if any(packet[k] is not None and type(packet[k]) is not bool for k in NULLABLE):
        return None
    return dict(packet)
