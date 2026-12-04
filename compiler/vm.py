"""ZHBC v1 栈式虚拟机。"""
from __future__ import annotations
import copy, json, math, sys
from pathlib import Path
from typing import TextIO
from .bytecode import compile_bytecode

MIN_I128 = -(1 << 127)
MAX_I128 = (1 << 127) - 1


class VMError(Exception):
    """字节码执行错误。"""


def display_value(value: object) -> str:
    """与 Rust VM 保持一致的中文字面值显示规则。"""
    if value is None:
        return "空"
    if value is True:
        return "真"
    if value is False:
        return "假"
    if isinstance(value, list):
        return "[" + ", ".join(display_value(item) for item in value) + "]"
    return str(value)

def values_equal(left: object, right: object) -> bool:
    """匹配 Rust VM：布尔值不等同于整数，数字跨整数/小数类型比较。"""
    if isinstance(left, bool) or isinstance(right, bool):
        return type(left) is type(right) and left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            values_equal(a, b) for a, b in zip(left, right)
        )
    return type(left) is type(right) and left == right


class VirtualMachine:
    def __init__(self, output: TextIO | None = None):
        self.output=output or sys.stdout
        self.stack=[]
        self.globals={}
        self.locals={}
        self.frames=[]

    def execute(self, program: list[list[object]]) -> dict[str,object]:
        # 每次执行都是独立程序实例，不能泄漏上一次的栈、全局变量或调用帧。
        self.stack = []
        self.globals = {}
        self.locals = {}
        self.frames = []
        _validate_instructions(program)
        pc=0
        while pc<len(program):
            ins=program[pc]; op,*args=ins
            if op=="PUSH_CONST": self.stack.append(args[0])
            elif op=="MAKE_LIST":
                count=args[0]
                if count>len(self.stack): raise VMError("MAKE_LIST：运行栈下溢")
                values=self.stack[-count:] if count else []
                if count: del self.stack[-count:]
                self.stack.append(list(values))
            elif op=="GET_INDEX":
                index=self._pop(op); target=self._pop(op)
                if not isinstance(target,list): raise VMError("GET_INDEX 只支持列表")
                if type(index) is not int: raise VMError("列表索引必须为整数")
                try: self.stack.append(target[index])
                except IndexError as exc: raise VMError("列表索引越界") from exc
            elif op=="SET_INDEX":
                value=self._pop(op); index=self._pop(op); target=self._pop(op)
                if not isinstance(target,list): raise VMError("SET_INDEX 只支持列表")
                if type(index) is not int: raise VMError("列表索引必须为整数")
                try: target[index]=value
                except IndexError as exc: raise VMError("列表索引越界") from exc
                self.stack.append(target)
            elif op=="LOAD_NAME":
                name=args[0]
                if name in self.locals: self.stack.append(copy.deepcopy(self.locals[name]))
                elif name in self.globals: self.stack.append(copy.deepcopy(self.globals[name]))
                else: raise VMError(f"变量尚未定义：{name}")
            elif op=="STORE_NAME":
                target=self.locals if self.frames else self.globals
                target[args[0]]=self._pop(op)
            elif op in {"NEG","NOT"}:
                value=self._pop(op)
                if op=="NEG":
                    if isinstance(value,bool) or not isinstance(value,(int,float)): raise VMError("NEG 只支持数字")
                    if type(value) is int and value == MIN_I128:
                        raise VMError("整数取负溢出")
                    result=-value
                    if isinstance(result,float) and not math.isfinite(result): raise VMError("NEG 运算结果不是有限数")
                    self.stack.append(result)
                else:
                    if not isinstance(value,bool): raise VMError("NOT 只支持布尔值")
                    self.stack.append(not value)
            elif op in {"ADD","SUB","MUL","DIV","MOD"}:
                right,left=self._pop(op),self._pop(op)
                if op=="ADD":
                    if isinstance(left, str) and isinstance(right, str):
                        result = left + right
                    elif (
                        isinstance(left, (int, float)) and not isinstance(left, bool)
                        and isinstance(right, (int, float)) and not isinstance(right, bool)
                    ):
                        result = left + right
                    else:
                        raise VMError("加法两侧必须同为数字或字符串")
                else:
                    if isinstance(left,bool) or isinstance(right,bool) or not isinstance(left,(int,float)) or not isinstance(right,(int,float)):
                        raise VMError(f"{op} 只支持数字")
                    if op=="SUB": result=left-right
                    elif op=="MUL": result=left*right
                    elif op=="DIV":
                        if right==0: raise VMError("除数不能为零")
                        result=left/right
                    else:
                        if right==0: raise VMError("取模除数不能为零")
                        result=left%right
                if isinstance(result, float) and not math.isfinite(result):
                    raise VMError(f"{op} 运算结果不是有限数")
                if type(result) is int and not MIN_I128 <= result <= MAX_I128:
                    raise VMError(f"{op} 整数运算溢出")
                if op == "MOD" and type(left) is int and type(right) is int and left == MIN_I128 and right == -1:
                    raise VMError("整数取模溢出")
                self.stack.append(result)
            elif op in {"EQ","NE","LT","LE","GT","GE"}:
                right,left=self._pop(op),self._pop(op)
                if op in {"LT","LE","GT","GE"}:
                    if isinstance(left,bool) or isinstance(right,bool) or not isinstance(left,(int,float)) or not isinstance(right,(int,float)):
                        raise VMError("大小比较只支持数字")
                if op=="EQ": result=values_equal(left, right)
                elif op=="NE": result=not values_equal(left, right)
                elif op=="LT": result=left<right
                elif op=="LE": result=left<=right
                elif op=="GT": result=left>right
                else: result=left>=right
                self.stack.append(result)
            elif op=="JUMP": pc=args[0]; continue
            elif op=="JUMP_IF_FALSE":
                condition=self._pop(op)
                if not isinstance(condition,bool): raise VMError("条件跳转需要布尔值")
                if not condition: pc=args[0]; continue
            elif op=="CALL":
                target,params=args
                values=[self._pop(op) for _ in params][::-1]
                self.frames.append((pc+1,self.locals))
                self.locals=dict(zip(params,values))
                pc=target; continue
            elif op=="RETURN":
                if not self.frames: raise VMError("RETURN 不在函数调用中")
                value=self._pop(op)
                pc,self.locals=self.frames.pop()
                self.stack.append(value)
                continue
            elif op=="PRINT": print(display_value(self._pop(op)),file=self.output)
            elif op=="HALT": return dict(self.globals)
            else: raise VMError(f"未知操作码：{op}")
            pc+=1
        raise VMError("字节码缺少 HALT 指令")

    def _pop(self,opcode):
        if not self.stack: raise VMError(f"{opcode}：运行栈下溢")
        return self.stack.pop()


def _validate_instructions(instructions: object) -> None:
    if not isinstance(instructions,list) or not instructions: raise VMError("字节码 instructions 必须是非空数组")
    arity={"PUSH_CONST":1,"MAKE_LIST":1,"GET_INDEX":0,"SET_INDEX":0,"LOAD_NAME":1,"STORE_NAME":1,"ADD":0,"SUB":0,"MUL":0,"DIV":0,"MOD":0,"NEG":0,"NOT":0,
      "EQ":0,"NE":0,"LT":0,"LE":0,"GT":0,"GE":0,"JUMP":1,"JUMP_IF_FALSE":1,"CALL":2,"RETURN":0,"PRINT":0,"HALT":0}
    calls=[]
    for i,ins in enumerate(instructions):
        if not isinstance(ins,list) or not ins: raise VMError(f"第 {i+1} 条指令结构错误")
        op,*args=ins
        if not isinstance(op,str) or op not in arity: raise VMError(f"第 {i+1} 条指令操作码无效：{op!r}")
        if len(args)!=arity[op]: raise VMError(f"{op} 指令参数数量错误")
        if op=="MAKE_LIST" and (type(args[0]) is not int or args[0]<0):
            raise VMError("MAKE_LIST 元素数量无效")
        if op=="PUSH_CONST":
            v=args[0]
            if v is not None and type(v) not in {str,int,float,bool}: raise VMError("PUSH_CONST 常量类型无效")
            if type(v) is int and not MIN_I128 <= v <= MAX_I128:
                raise VMError("PUSH_CONST 整数超出 i128 范围")
            if isinstance(v,float) and not math.isfinite(v): raise VMError("PUSH_CONST 不允许非有限浮点数")
        if op in {"LOAD_NAME","STORE_NAME"} and (not isinstance(args[0],str) or not args[0].isidentifier()):
            raise VMError(f"{op} 的变量名无效")
        if op in {"JUMP","JUMP_IF_FALSE"}:
            if type(args[0]) is not int or not 0<=args[0]<len(instructions): raise VMError(f"{op} 跳转目标无效")
        if op=="CALL":
            target,params=args
            if type(target) is not int or not 0<=target<len(instructions): raise VMError("CALL 目标无效")
            if (
                not isinstance(params, list)
                or any(not isinstance(x, str) or not x.isidentifier() for x in params)
                or len(params) != len(set(params))
            ):
                raise VMError("CALL 参数名称无效或重复")
            calls.append(target)
    # 主程序与函数入口分别验证，不能让函数路径借道 HALT 终止整个 VM。
    roots=[(0,False), *((target,True) for target in calls)]
    for root,is_function in roots:
        work=[(root,0)]
        seen_depth={}
        reached_terminal=False
        while work:
            pc,depth=work.pop()
            if pc<0 or pc>=len(instructions):
                raise VMError("控制流跳出字节码范围")
            if pc in seen_depth:
                if seen_depth[pc]!=depth:
                    raise VMError(f"控制流在第 {pc+1} 条指令处栈深度不一致")
                continue
            seen_depth[pc]=depth
            op,*args=instructions[pc]
            if op=="CALL":
                effect=1-len(args[1])
            elif op=="MAKE_LIST":
                effect=1-args[0]
            else:
                effect={"PUSH_CONST":1,"LOAD_NAME":1,"GET_INDEX":-1,"SET_INDEX":-2,
                    "STORE_NAME":-1,"NEG":0,"NOT":0,"ADD":-1,"SUB":-1,"MUL":-1,
                    "DIV":-1,"MOD":-1,"EQ":-1,"NE":-1,"LT":-1,"LE":-1,
                    "GT":-1,"GE":-1,"JUMP":0,"JUMP_IF_FALSE":-1,
                    "RETURN":-1,"PRINT":-1,"HALT":0}[op]
            after=depth+effect
            if after<0:
                raise VMError(f"第 {pc+1} 条指令会导致运行栈下溢")
            if op=="HALT":
                if is_function:
                    raise VMError("函数控制流不能到达 HALT；必须通过 RETURN 返回")
                if pc!=len(instructions)-1 or after!=0:
                    raise VMError("HALT 必须位于末尾且运行栈为空")
                reached_terminal=True
                continue
            if op=="RETURN":
                if not is_function:
                    raise VMError("主程序控制流不能执行 RETURN")
                reached_terminal=True
                continue
            if op=="JUMP":
                work.append((args[0],after))
                continue
            if op=="JUMP_IF_FALSE":
                work.append((args[0],after))
            if pc+1>=len(instructions):
                raise VMError("函数控制流缺少 RETURN" if is_function else "程序缺少 HALT")
            work.append((pc+1,after))
        if not reached_terminal:
            raise VMError("函数入口没有可达的 RETURN" if is_function else "主程序没有可达的 HALT")
    if instructions[-1][0]!="HALT": raise VMError("字节码必须以 HALT 结束")


def run_source(source: str, output: TextIO | None = None) -> dict[str,object]:
    return VirtualMachine(output=output).execute(compile_bytecode(source))

def bytecode_json(source: str) -> str:
    return json.dumps({"format":"ZHBC","version":1,"instructions":compile_bytecode(source)},ensure_ascii=False,indent=2)

def load_bytecode(path: Path) -> list[list[object]]:
    try: artifact=json.loads(path.read_text(encoding="utf-8"))
    except (OSError,UnicodeError,json.JSONDecodeError) as exc: raise VMError(f"无法读取字节码文件：{exc}") from exc
    if not isinstance(artifact,dict): raise VMError("字节码文件格式错误：根节点必须是对象")
    if artifact.get("format")!="ZHBC": raise VMError("不支持的字节码格式标识")
    version=artifact.get("version")
    if type(version) is not int or version!=1: raise VMError(f"不支持的字节码版本：{version!r}")
    instructions=artifact.get("instructions"); _validate_instructions(instructions); return instructions

def run_bytecode_file(path: Path, output: TextIO | None = None) -> dict[str,object]:
    return VirtualMachine(output=output).execute(load_bytecode(path))
