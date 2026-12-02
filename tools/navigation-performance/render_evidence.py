# Never copy arbitrary exception details or document-derived strings into a receipt.
BROWSER_REASONS=frozenset("""
    DOCUMENT_EXCEPTION DOCUMENT_UNIQUE DOCUMENT_IDENTITY DOCUMENT_HEADING DOCUMENT_ERROR_SHELL DOCUMENT_INPUT_PRESENT DOCUMENT_CONTROL
    DOCUMENT_EDITABLE DOCUMENT_OTHER_TEXT DOCUMENT_FILE DOCUMENT_NUMBER DOCUMENT_OTHER_INPUT
    DOCUMENT_INITIAL DOCUMENT_GRID VIEWPORT_EXCEPTION VIEWPORT_MOBILE VIEWPORT_INVENTORY
    VIEWPORT_VISIBLE VIEWPORT_STYLE VIEWPORT_BOUNDS_HEADING VIEWPORT_BOUNDS_RESULT VIEWPORT_BOUNDS_INPUT
    VIEWPORT_EMBED_OR_DIALOG VIEWPORT_FONTS VIEWPORT_CLIP_X VIEWPORT_CLIP_Y VIEWPORT_HIT
    VIEWPORT_INK VIEWPORT_RANGES VIEWPORT_EMPTY_TEXT VIEWPORT_PLACEHOLDER VIEWPORT_AREA VIEWPORT_CROP
    VIEWPORT_GENERATED VIEWPORT_IMAGE VIEWPORT_OVERLAP VIEWPORT_CROP_COUNT HEADING_COUNT
    HEADING_INVISIBLE HEADING_FONTS HEADING_BOUND HEADING_OTHER HEADING_TEXT HEADING_URL
""".split())
HOST_REASONS={'GENERATOR_EXIT','GENERATOR_SIZE','EVALUATION_GATE','CDP_EXCEPTION','READ_STATE',
              'DOCUMENT_URL','H1_NODE','AUDIT_PRESENTATION','UNCLASSIFIED'}
DOCUMENT_STATES={'PRE_GRANT','UNPROVEN','NAV_COMMAND_CONFIRMED','DELIVERED','DELIVERED_ACK_TERMINAL'}

def validated_pair(pair):
    roles=('HEADING','INPUT','RESULT','INPUT_WRAP','RESULT_WRAP','NOTICE_SHELL_MATCH','NOTICE_SHELL_CARD_INLINE_NONE','OTHER')
    tags=('H1','TEXTAREA','SPAN','DIV','ARTICLE','MAIN','ASIDE','LABEL','OTHER')
    edges=('START','END','FULL','INNER')
    if type(pair) is not list or len(pair)!=9:
        return None
    for val,allowed in zip(pair,(roles,tags,roles,tags,('DESC','SIB','BRANCH'),edges,edges)):
        if type(val) is not str or val not in allowed:
            return None
    if any(type(n) is not int or not 1<=n<=limit for n,limit in zip(pair[7:],(1648,3292))):
        return None
    return list(pair)


def public_render(reason,document,pair=None):
    result=dict(reason=reason if type(reason) is str and reason in BROWSER_REASONS|HOST_REASONS else 'UNCLASSIFIED',
                document=document if type(document) is str and document in DOCUMENT_STATES else 'UNPROVEN')
    if result['reason']=='VIEWPORT_OVERLAP':
        checked=validated_pair(pair)
        if checked is not None:
            result['pair']=checked
    return result


def filter_receipt(receipt):
    evidence=receipt.pop('renderEvidence',None)
    if receipt.get('state')=='FAILED' and receipt.get('first')=='RENDER_WITNESS' and type(evidence) is dict:
        pair=evidence.get('pair') if type(receipt.get('index')) is int and receipt['index']==196 else None
        receipt['renderEvidence']=public_render(evidence.get('reason'),evidence.get('document'),pair)
