use serde_json::Value;
use std::collections::HashMap;
use std::env;
use std::fs;
use std::path::Path;
use std::process::{self, Command};

#[derive(Debug, Clone, PartialEq)]
enum VmValue { String(String), Number(f64), Integer(i128) }

#[derive(Debug)]
struct VmError(String);

type Instruction = Vec<Value>;

fn fail(message: impl Into<String>) -> VmError { VmError(message.into()) }

fn valid_name(name: &str) -> bool {
    let mut chars = name.chars();
    match chars.next() {
        Some(first) if first == '_' || first.is_alphabetic() => {}
        _ => return false,
    }
    chars.all(|c| c == '_' || c.is_alphanumeric())
}

fn parse_constant(value: &Value) -> Result<VmValue, VmError> {
    if let Some(s) = value.as_str() { return Ok(VmValue::String(s.to_owned())); }
    let number = value.as_number().ok_or_else(|| fail("PUSH_CONST 只允许字符串或数字常量"))?;
    if let Some(i) = number.as_i64() { return Ok(VmValue::Integer(i as i128)); }
    if let Some(u) = number.as_u64() { return Ok(VmValue::Integer(u as i128)); }
    let f = number.as_f64().ok_or_else(|| fail("无效数字常量"))?;
    if !f.is_finite() { return Err(fail("不允许非有限浮点数")); }
    Ok(VmValue::Number(f))
}

fn validate(instructions: &[Instruction]) -> Result<(), VmError> {
    if instructions.is_empty() { return Err(fail("字节码 instructions 必须是非空数组")); }
    let mut depth: i64 = 0;
    let mut halt_count = 0usize;
    for (index, instruction) in instructions.iter().enumerate() {
        if instruction.is_empty() { return Err(fail(format!("第 {} 条指令结构错误", index + 1))); }
        let opcode = instruction[0].as_str().ok_or_else(|| fail(format!("第 {} 条指令操作码必须是字符串", index + 1)))?;
        let operands = &instruction[1..];
        let arity = match opcode {
            "PUSH_CONST" | "LOAD_NAME" | "STORE_NAME" => 1,
            "ADD" | "SUB" | "MUL" | "DIV" | "PRINT" | "HALT" => 0,
            _ => return Err(fail(format!("第 {} 条指令操作码无效：{}", index + 1, opcode))),
        };
        if operands.len() != arity { return Err(fail(format!("{} 指令参数数量错误", opcode))); }
        match opcode {
            "PUSH_CONST" => { parse_constant(&operands[0])?; depth += 1; }
            "LOAD_NAME" | "STORE_NAME" => {
                let name = operands[0].as_str().ok_or_else(|| fail(format!("{} 的变量名必须是字符串", opcode)))?;
                if !valid_name(name) { return Err(fail(format!("{} 的变量名无效：{}", opcode, name))); }
                if opcode == "LOAD_NAME" { depth += 1; } else { depth -= 1; }
            }
            "ADD" | "SUB" | "MUL" | "DIV" | "PRINT" => depth -= 1,
            "HALT" => {
                halt_count += 1;
                if index != instructions.len() - 1 { return Err(fail("HALT 必须是最后一条指令")); }
                if depth != 0 { return Err(fail("HALT 时运行栈必须为空")); }
            }
            _ => unreachable!(),
        }
        if depth < 0 { return Err(fail(format!("第 {} 条指令会导致运行栈下溢", index + 1))); }
    }
    if halt_count != 1 { return Err(fail("字节码必须且只能包含一条 HALT 指令")); }
    Ok(())
}

fn add(left: VmValue, right: VmValue) -> Result<VmValue, VmError> {
    match (left, right) {
        (VmValue::String(a), VmValue::String(b)) => Ok(VmValue::String(a + &b)),
        (VmValue::Integer(a), VmValue::Integer(b)) => a.checked_add(b).map(VmValue::Integer).ok_or_else(|| fail("整数加法溢出")),
        (VmValue::Integer(a), VmValue::Number(b)) => {
            let result = a as f64 + b;
            if result.is_finite() { Ok(VmValue::Number(result)) } else { Err(fail("浮点加法结果溢出")) }
        }
        (VmValue::Number(a), VmValue::Integer(b)) => {
            let result = a + b as f64;
            if result.is_finite() { Ok(VmValue::Number(result)) } else { Err(fail("浮点加法结果溢出")) }
        }
        (VmValue::Number(a), VmValue::Number(b)) => {
            let result = a + b;
            if result.is_finite() { Ok(VmValue::Number(result)) } else { Err(fail("浮点加法结果溢出")) }
        }
        (a, b) => Err(fail(format!("不能执行加法：{} + {}", display(&a), display(&b)))),
    }
}

fn numeric(left: VmValue, right: VmValue, opcode: &str) -> Result<VmValue, VmError> {
    let (a, b) = match (left, right) {
        (VmValue::Integer(a), VmValue::Integer(b)) if opcode != "DIV" => {
            let result = match opcode {
                "SUB" => a.checked_sub(b),
                "MUL" => a.checked_mul(b),
                _ => None,
            }.ok_or_else(|| fail(format!("{} 整数运算溢出", opcode)))?;
            return Ok(VmValue::Integer(result));
        }
        (VmValue::Integer(a), VmValue::Integer(b)) => (a as f64, b as f64),
        (VmValue::Integer(a), VmValue::Number(b)) => (a as f64, b),
        (VmValue::Number(a), VmValue::Integer(b)) => (a, b as f64),
        (VmValue::Number(a), VmValue::Number(b)) => (a, b),
        (a, b) => return Err(fail(format!("{} 只支持数字，收到 {} 与 {}", opcode, display(&a), display(&b)))),
    };
    if opcode == "DIV" && b == 0.0 { return Err(fail("除数不能为零")); }
    let result = match opcode {
        "SUB" => a - b,
        "MUL" => a * b,
        "DIV" => a / b,
        _ => return Err(fail(format!("未知数值运算：{}", opcode))),
    };
    if !result.is_finite() { return Err(fail(format!("{} 运算结果溢出", opcode))); }
    Ok(VmValue::Number(result))
}

fn display(value: &VmValue) -> String {
    match value {
        VmValue::String(s) => s.clone(),
        VmValue::Integer(i) => i.to_string(),
        VmValue::Number(n) => if n.fract() == 0.0 { format!("{:.1}", n) } else { n.to_string() },
    }
}

fn execute(instructions: &[Instruction]) -> Result<HashMap<String, VmValue>, VmError> {
    validate(instructions)?;
    let mut stack: Vec<VmValue> = Vec::new();
    let mut globals: HashMap<String, VmValue> = HashMap::new();
    for instruction in instructions {
        match instruction[0].as_str().unwrap() {
            "PUSH_CONST" => stack.push(parse_constant(&instruction[1])?),
            "LOAD_NAME" => {
                let name = instruction[1].as_str().unwrap();
                let value = globals.get(name).cloned().ok_or_else(|| fail(format!("变量尚未定义：{}", name)))?;
                stack.push(value);
            }
            "STORE_NAME" => {
                let value = stack.pop().ok_or_else(|| fail("STORE_NAME：运行栈下溢"))?;
                globals.insert(instruction[1].as_str().unwrap().to_owned(), value);
            }
            "ADD" => {
                let right = stack.pop().ok_or_else(|| fail("ADD：运行栈下溢"))?;
                let left = stack.pop().ok_or_else(|| fail("ADD：运行栈下溢"))?;
                stack.push(add(left, right)?);
            }
            "SUB" | "MUL" | "DIV" => {
                let opcode = instruction[0].as_str().unwrap();
                let right = stack.pop().ok_or_else(|| fail(format!("{}：运行栈下溢", opcode)))?;
                let left = stack.pop().ok_or_else(|| fail(format!("{}：运行栈下溢", opcode)))?;
                stack.push(numeric(left, right, opcode)?);
            }
            "PRINT" => {
                let value = stack.pop().ok_or_else(|| fail("PRINT：运行栈下溢"))?;
                println!("{}", display(&value));
            }
            "HALT" => return Ok(globals),
            _ => unreachable!(),
        }
    }
    Err(fail("字节码缺少 HALT 指令"))
}

fn run_file(path: &str) -> Result<(), VmError> {
    let content = fs::read_to_string(path).map_err(|e| fail(format!("无法读取字节码文件：{}", e)))?;
    let artifact: Value = serde_json::from_str(&content).map_err(|e| fail(format!("字节码 JSON 格式错误：{}", e)))?;
    if artifact.get("format").and_then(Value::as_str) != Some("ZHBC") { return Err(fail("不支持的字节码格式标识")); }
    let version = artifact.get("version").ok_or_else(|| fail("字节码文件缺少 version"))?;
    if version.as_u64() != Some(1) { return Err(fail(format!("不支持的字节码版本：{}", version))); }
    let raw = artifact.get("instructions").and_then(Value::as_array).ok_or_else(|| fail("字节码 instructions 必须是数组"))?;
    let mut instructions = Vec::with_capacity(raw.len());
    for item in raw {
        instructions.push(item.as_array().ok_or_else(|| fail("指令必须是数组"))?.clone());
    }
    execute(&instructions)?;
    Ok(())
}

fn run_container(path: &str) -> Result<(), VmError> {
    let source = Path::new(path).canonicalize().map_err(|e| fail(format!("无法定位字节码文件：{}", e)))?;
    if !source.is_file() { return Err(fail("字节码路径不是普通文件")); }
    let engine = env::var("ZHONG_CONTAINER_ENGINE").unwrap_or_default();
    let candidates: Vec<&str> = if engine.is_empty() { vec!["podman", "docker"] } else { vec![engine.as_str()] };
    let mut selected = None;
    for candidate in candidates {
        if Command::new(candidate).arg("--version").output().map(|o| o.status.success()).unwrap_or(false) {
            selected = Some(candidate.to_owned());
            break;
        }
    }
    let engine = selected.ok_or_else(|| fail("容器模式需要已安装并可用的 Podman 或 Docker；原生模式不需要容器引擎"))?;
    let mount = format!("type=bind,src={},dst=/input/program.zhbc.json,readonly", source.display());
    let status = Command::new(&engine)
        .args(["run", "--rm", "--network", "none", "--read-only", "--cap-drop=ALL",
               "--security-opt=no-new-privileges", "--memory=128m", "--cpus=1",
               "--pids-limit=32", "--mount"])
        .arg(mount)
        .args(["zhong-vm:local", "/input/program.zhbc.json"])
        .status()
        .map_err(|e| fail(format!("无法启动容器引擎 {}：{}", engine, e)))?;
    if !status.success() { return Err(fail(format!("容器执行失败，退出状态：{}", status))); }
    Ok(())
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() == 2 && (args[1] == "--help" || args[1] == "-h") {
        println!("中文编译器 Rust 虚拟机\n用法：zhong-vm [--native|--container] <ZHBC文件>\n默认模式：native\n容器模式需要本机 Docker 或 Podman，以及 zhong-vm:local 镜像。");
        process::exit(0);
    }
    let (mode, path) = match args.as_slice() {
        [_, path] => ("native", path.as_str()),
        [_, flag, path] if flag == "--native" => ("native", path.as_str()),
        [_, flag, path] if flag == "--container" => ("container", path.as_str()),
        _ => {
            eprintln!("用法：zhong-vm [--native|--container] <ZHBC文件>");
            process::exit(2);
        }
    };
    let result = if mode == "container" { run_container(path) } else { run_file(path) };
    if let Err(error) = result {
        eprintln!("运行错误：{}", error.0);
        process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn row(values: Vec<Value>) -> Instruction { values }
    fn s(value: &str) -> Value { Value::String(value.to_owned()) }

    #[test]
    fn validates_sample_program() {
        let program = vec![
            row(vec![s("PUSH_CONST"), s("世界")]), row(vec![s("STORE_NAME"), s("名称")]),
            row(vec![s("PUSH_CONST"), s("你好，")]), row(vec![s("LOAD_NAME"), s("名称")]),
            row(vec![s("ADD")]), row(vec![s("PRINT")]), row(vec![s("HALT")]),
        ];
        assert!(validate(&program).is_ok());
    }
    #[test]
    fn rejects_stack_underflow() {
        let program = vec![row(vec![s("PRINT")]), row(vec![s("HALT")])];
        assert!(validate(&program).is_err());
    }
    #[test]
    fn rejects_unknown_opcode() {
        let program = vec![row(vec![s("EXEC")]), row(vec![s("HALT")])];
        assert!(validate(&program).is_err());
    }
    #[test]
    fn rejects_non_final_halt() {
        let program = vec![row(vec![s("HALT")]), row(vec![s("HALT")])];
        assert!(validate(&program).is_err());
    }
    #[test]
    fn concatenates_strings() {
        let result = add(VmValue::String("你好".into()), VmValue::String("世界".into())).unwrap();
        assert_eq!(result, VmValue::String("你好世界".into()));
    }

    #[test]
    fn performs_numeric_arithmetic() {
        assert_eq!(numeric(VmValue::Integer(9), VmValue::Integer(4), "SUB").unwrap(), VmValue::Integer(5));
        assert_eq!(numeric(VmValue::Integer(3), VmValue::Integer(4), "MUL").unwrap(), VmValue::Integer(12));
        assert_eq!(numeric(VmValue::Integer(9), VmValue::Integer(2), "DIV").unwrap(), VmValue::Number(4.5));
    }

    #[test]
    fn rejects_division_by_zero() {
        assert!(numeric(VmValue::Integer(1), VmValue::Integer(0), "DIV").is_err());
    }

    #[test]
    fn rejects_string_subtraction() {
        assert!(numeric(VmValue::String("甲".into()), VmValue::String("乙".into()), "SUB").is_err());
    }
}
