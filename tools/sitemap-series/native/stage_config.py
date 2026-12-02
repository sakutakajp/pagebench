# Imported only by the fresh per-page process, before loading the controller.
import sys
from campaign import target
if len(sys.argv)!=3 or sys.argv[1] not in ('--page','--inspect-page','--sealed-broker','--sample-closed') or not sys.argv[2].isascii() or not sys.argv[2].isdecimal():
    raise ValueError('PAGE_ARGV')
INDEX=int(sys.argv[2])
if str(INDEX)!=sys.argv[2]:raise ValueError('PAGE_ARGV')
DOC=target(INDEX)['target']
