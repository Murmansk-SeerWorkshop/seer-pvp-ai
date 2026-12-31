"""公开版离线工具入口。"""
from pathlib import Path
import sys, subprocess, shlex
from datetime import datetime
from tests import CORE_TESTS, DESKTOP_TESTS

ROOT=Path(__file__).resolve().parent
FROZEN=getattr(sys,'frozen',False)
# A single-file EXE unpacks its resources into a temporary directory.
HOME=Path(sys.executable).resolve().parent if FROZEN else ROOT
RECORDS=HOME/'运行记录'
TESTS = CORE_TESTS + (DESKTOP_TESTS if FROZEN else ())

def run(*args):
    if not FROZEN and args[0].endswith('.py'):
        args = ('-m', args[0][:-3].replace('/', '.'), *args[1:])
    flag='--tool' if FROZEN else '-B'
    return subprocess.run([sys.executable,flag,*map(str,args)],cwd=ROOT).returncode

def report_path(path,stamp):
    if not FROZEN or not path.is_relative_to(ROOT):
        return path
    # Bundled files disappear when the program exits.
    import shutil
    folder=RECORDS/stamp
    folder.mkdir(parents=True,exist_ok=True)
    return shutil.copyfile(path,folder/path.name)


def main():
    while True:
        print("""
巅峰文字模拟器与对局助手   ·   仅限非商业使用

 1   巅峰 242 只 · 自选双方阵容与招式，未实现效果会跳过
 2   查看 242 只精灵和技能数量
 3   标准 24 只 · 自选双方阵容与招式
 4   从本地录屏提取候选读数（macOS）
 5   验证结算、读屏和数据记录
 6   录像片段与实机结算核对
 7   BP 参考 · 按公开图鉴和榜单排序
 9   打开双榜资料核对页
17   打开逐回合核对页
20   网页看板 · 读取窗口、截图与录屏
22   固定演示 · 每次取合法动作首项，保存回放
 l   查看非商业使用许可
 q   退出
""")
        choice = input("选择功能 > ").strip().lower()
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        if choice in ('q', 'quit', 'exit'):
            break
        if choice in ('1', '21'):
            run('pvp/__main__.py', '--choose')
        elif choice == '2':
            run('pvp/__main__.py', '--list')
        elif choice == '3':
            run('pvp/__main__.py', '--standard', '--choose')
        elif choice=='4':
            if sys.platform!='darwin':
                print('此工具依赖 macOS 的 Apple Vision。在 Windows 上可用菜单 20 导入录屏。')
                continue
            raw=input("拖入一段本地录屏或粘贴其路径，按回车 > ").strip()
            if not raw:continue
            path=Path(raw).expanduser()
            if not path.is_file():
                try:path=Path(shlex.split(raw)[0]).expanduser()
                except (IndexError,ValueError):pass
            if not path.is_file():
                print('未找到该文件。')
                continue
            out=RECORDS/stamp
            run('replays/extractor/extract.py',path.resolve(),'-o',out,'--game',path.stem+'-'+stamp)
        elif choice == '5':
            run('-m', 'unittest', '-v', *TESTS)
        elif choice == '6':
            run('pvp/__main__.py', '--audit')
        elif choice == '7':
            run('tools/draft.py')
        elif choice in ('9', '17'):
            import webbrowser
            name = 'data/roster/ranked120/双榜资料核对.html' if choice == '9' else 'replays/逐回合核对.html'
            path = report_path(ROOT / name, stamp)
            print('离线核对页', path)
            webbrowser.open(path.as_uri())
        elif choice == '20':
            run('liveboard/server.py')
        elif choice == '22':
            out = RECORDS / stamp
            out.mkdir(parents=True)
            run('pvp/__main__.py', '--auto', '--save', out / '巅峰文字回放.json')
        elif choice == 'l':
            print((ROOT / 'LICENSE').read_text(encoding='utf8'))
        else:
            continue
        input("按回车返回菜单。")


if __name__ == '__main__':
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print('\n已退出。')
