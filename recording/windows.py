from dataclasses import dataclass


@dataclass(frozen=True)
class AudioWindow:
    start_ms: int
    end_ms: int


def validate_window(duration_ms, start_ms, end_ms):
    if type(duration_ms) is not int or duration_ms <= 0:
        raise ValueError('录音时长须为正整数毫秒')
    if type(start_ms) is not int or type(end_ms) is not int:
        raise ValueError('回听边界须为整数毫秒')
    if not 0 <= start_ms < end_ms <= duration_ms:
        raise ValueError('回听范围为空、倒序或超出录音时长')
    return AudioWindow(start_ms, end_ms)


def validate_named_windows(duration_ms, windows):
    if not isinstance(windows, dict) or not windows:
        raise ValueError('须提供具名回听段')
    checked = {}
    for name, span in windows.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError('具名回听段名称不能为空')
        if not isinstance(span, dict) or set(span) != {'start_ms', 'end_ms'}:
            raise ValueError('具名回听段须提供 start_ms 和 end_ms')
        checked[name] = validate_window(duration_ms, span['start_ms'], span['end_ms'])
    return checked
