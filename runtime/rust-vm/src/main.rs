use serde_json::Value;
use std::collections::{HashMap, VecDeque};
use std::env;
use std::fs;
use std::path::Path;
use std::process::{self, Command};

#[derive(Debug, Clone, PartialEq)]
enum VmValue { String(String), Number(f64), Integer(i128), Boolean(bool), Null, List(Vec<VmValue>) }
#[derive(Debug)]
struct VmError(String);
type Instruction = Vec<Value>;
struct Frame { return_pc: usize, locals: HashMap<String, VmValue> }
fn fail(message: impl Into<String>) -> VmError { VmError(message.into()) }

fn valid_name(name: &str) -> bool {
    let mut chars = name.chars();
    match chars.next() {
        Some(c) if c == '_' || unicode_ident::is_xid_start(c) => {}
        _ => return false,
    }
    chars.all(|c| c == '_' || unicode_ident::is_xid_continue(c))
}
fn parse_constant(v:&Value)->Result<VmValue,VmError>{
    if v.is_null(){return Ok(VmValue::Null)}
    if v.is_array(){return Err(fail("PUSH_CONST 常量类型无效"))}
    if let Some(b)=v.as_bool(){return Ok(VmValue::Boolean(b))}
    if let Some(s)=v.as_str(){return Ok(VmValue::String(s.to_owned()))}
    let n=v.as_number().ok_or_else(||fail("PUSH_CONST 常量类型无效"))?;
    let raw=n.to_string();
    if !raw.contains('.') && !raw.contains('e') && !raw.contains('E') {
        return raw.parse::<i128>().map(VmValue::Integer)
            .map_err(|_|fail("整数常量超出 i128 范围"));
    }
    let f=n.as_f64().ok_or_else(||fail("无效数字常量"))?;
    if !f.is_finite(){return Err(fail("不允许非有限浮点数"))}
    Ok(VmValue::Number(f))
}
fn validate(code:&[Instruction])->Result<(),VmError>{
    if code.is_empty(){return Err(fail("字节码 instructions 必须是非空数组"))}
    let mut roots=Vec::new();
    for (i,row) in code.iter().enumerate(){
        if row.is_empty(){return Err(fail(format!("第 {} 条指令结构错误",i+1)))}
        let op=row[0].as_str().ok_or_else(||fail("操作码必须是字符串"))?;
        let args=&row[1..];
        let arity=match op{
            "PUSH_CONST"|"LOAD_NAME"|"STORE_NAME"|"JUMP"|"JUMP_IF_FALSE"|"MAKE_LIST"=>1,
            "CALL"=>2,
            "GET_INDEX"|"SET_INDEX"|"ADD"|"SUB"|"MUL"|"DIV"|"MOD"|"NEG"|"NOT"|"EQ"|"NE"|"LT"|"LE"|"GT"|"GE"|"RETURN"|"PRINT"|"HALT"=>0,
            _=>return Err(fail(format!("未知操作码：{}",op)))
        };
        if args.len()!=arity{return Err(fail(format!("{} 指令参数数量错误",op)))}
        match op{
            "PUSH_CONST"=>{parse_constant(&args[0])?;}
            "MAKE_LIST"=>{
                let count=args[0].as_u64().ok_or_else(||fail("MAKE_LIST 元素数量必须为非负整数"))?;
                i64::try_from(count).map_err(|_|fail("MAKE_LIST 元素数量超出虚拟机范围"))?;
                usize::try_from(count).map_err(|_|fail("MAKE_LIST 元素数量超出平台范围"))?;
            }
            "LOAD_NAME"|"STORE_NAME"=>{let n=args[0].as_str().ok_or_else(||fail("变量名必须是字符串"))?;if !valid_name(n){return Err(fail("变量名无效"))}}
            "JUMP"|"JUMP_IF_FALSE"=>{
                let raw=args[0].as_u64().ok_or_else(||fail("跳转目标必须是非负整数"))?;
                let t=usize::try_from(raw).map_err(|_|fail("跳转目标超出平台范围"))?;
                if t>=code.len(){return Err(fail("跳转目标越界"))}
            }
            "CALL"=>{
                let raw=args[0].as_u64().ok_or_else(||fail("CALL 目标必须是非负整数"))?;
                let t=usize::try_from(raw).map_err(|_|fail("CALL 目标超出平台范围"))?;
                if t>=code.len(){return Err(fail("CALL 目标越界"))}
                let ps=args[1].as_array().ok_or_else(||fail("CALL 参数列表无效"))?;
                if ps.iter().any(|p|p.as_str().map(|s|!valid_name(s)).unwrap_or(true))
                    || ps.iter().enumerate().any(|(i, p)| ps[..i].contains(p)) {
                    return Err(fail("CALL 参数名称无效或重复"));
                }
                roots.push(t);
            }
            _=>{}
        }
    }
    roots.sort_unstable();roots.dedup();
    let mut entries=vec![(0usize,false)];
    entries.extend(roots.into_iter().map(|target|(target,true)));
    for (root,is_function) in entries{
        let mut q:VecDeque<(usize,i64)>=VecDeque::from([(root,0)]);
        let mut depths:HashMap<usize,i64>=HashMap::new();
        let mut reached_terminal=false;
        while let Some((pc,depth))=q.pop_front(){
            if pc>=code.len(){return Err(fail("控制流跳出字节码范围"))}
            if let Some(old)=depths.get(&pc){
                if *old!=depth{return Err(fail(format!("第 {} 条指令栈深度不一致",pc+1)))}
                continue
            }
            depths.insert(pc,depth);
            let row=&code[pc];let op=row[0].as_str().unwrap();let args=&row[1..];
            let effect:i64=match op{
                "PUSH_CONST"|"LOAD_NAME"=>1,
                "MAKE_LIST"=>{
                    let count=i64::try_from(args[0].as_u64().unwrap()).map_err(|_|fail("MAKE_LIST 元素数量超出虚拟机范围"))?;
                    1i64.checked_sub(count).ok_or_else(||fail("MAKE_LIST 栈效应溢出"))?
                },
                "GET_INDEX"=>-1,"SET_INDEX"=>-2,
                "STORE_NAME"|"PRINT"|"RETURN"|"JUMP_IF_FALSE"=>-1,
                "NEG"|"NOT"=>0,
                "ADD"|"SUB"|"MUL"|"DIV"|"MOD"|"EQ"|"NE"|"LT"|"LE"|"GT"|"GE"=>-1,
                "CALL"=>{
                    let count=i64::try_from(args[1].as_array().unwrap().len()).map_err(|_|fail("CALL 参数数量超出虚拟机范围"))?;
                    1i64.checked_sub(count).ok_or_else(||fail("CALL 栈效应溢出"))?
                },
                _=>0
            };
            let after=depth.checked_add(effect).ok_or_else(||fail("字节码栈深度溢出"))?;
            if after<0{return Err(fail(format!("第 {} 条指令运行栈下溢",pc+1)))}
            match op{
                "HALT"=>{
                    if is_function{return Err(fail("函数控制流不能到达 HALT；必须通过 RETURN 返回"))}
                    if pc+1!=code.len()||after!=0{return Err(fail("HALT 必须在末尾且栈为空"))}
                    reached_terminal=true;
                },
                "RETURN"=>{
                    if !is_function{return Err(fail("主程序控制流不能执行 RETURN"))}
                    reached_terminal=true;
                },
                "JUMP"=>q.push_back((args[0].as_u64().unwrap() as usize,after)),
                "JUMP_IF_FALSE"=>{
                    q.push_back((args[0].as_u64().unwrap() as usize,after));
                    if pc+1>=code.len(){return Err(fail(if is_function{"函数控制流缺少 RETURN"}else{"程序缺少 HALT"}))}
                    q.push_back((pc+1,after));
                },
                _=>{
                    if pc+1>=code.len(){return Err(fail(if is_function{"函数控制流缺少 RETURN"}else{"程序缺少 HALT"}))}
                    q.push_back((pc+1,after));
                }
            }
        }
        if !reached_terminal{return Err(fail(if is_function{"函数入口没有可达的 RETURN"}else{"主程序没有可达的 HALT"}))}
    }
    if code.last().and_then(|r|r.first()).and_then(Value::as_str)!=Some("HALT"){return Err(fail("字节码必须以 HALT 结束"))}
    Ok(())
}
fn display(v:&VmValue)->String{match v{VmValue::String(s)=>s.clone(),VmValue::Integer(i)=>i.to_string(),VmValue::Number(n)=>if n.fract()==0.0{format!("{:.1}",n)}else{n.to_string()},VmValue::Boolean(b)=>if *b{"真".into()}else{"假".into()},VmValue::Null=>"空".into(),VmValue::List(items)=>format!("[{}]",items.iter().map(display).collect::<Vec<_>>().join(", "))}}
fn add(a:VmValue,b:VmValue)->Result<VmValue,VmError>{match(a,b){
    (VmValue::String(x),VmValue::String(y))=>Ok(VmValue::String(x+&y)),
    (VmValue::Integer(x),VmValue::Integer(y))=>x.checked_add(y).map(VmValue::Integer).ok_or_else(||fail("整数加法溢出")),
    (VmValue::Integer(x),VmValue::Number(y))=>{let r=x as f64+y;if r.is_finite(){Ok(VmValue::Number(r))}else{Err(fail("浮点加法溢出"))}},
    (VmValue::Number(x),VmValue::Integer(y))=>{let r=x+y as f64;if r.is_finite(){Ok(VmValue::Number(r))}else{Err(fail("浮点加法溢出"))}},
    (VmValue::Number(x),VmValue::Number(y))=>{let r=x+y;if r.is_finite(){Ok(VmValue::Number(r))}else{Err(fail("浮点加法溢出"))}},
    (x,y)=>Err(fail(format!("不能执行加法：{} + {}",display(&x),display(&y))))
}}
fn numeric(a:VmValue,b:VmValue,op:&str)->Result<VmValue,VmError>{
    if let (VmValue::Integer(x),VmValue::Integer(y))=(&a,&b){
        if op=="SUB"{return x.checked_sub(*y).map(VmValue::Integer).ok_or_else(||fail("整数减法溢出"))}
        if op=="MUL"{return x.checked_mul(*y).map(VmValue::Integer).ok_or_else(||fail("整数乘法溢出"))}
        if op=="MOD"{if *y==0{return Err(fail("取模除数不能为零"))}let rem=x.checked_rem(*y).ok_or_else(||fail("整数取模溢出"))?;let adjusted=if rem!=0&&((rem<0)!=(*y<0)){rem.checked_add(*y).ok_or_else(||fail("整数取模溢出"))?}else{rem};return Ok(VmValue::Integer(adjusted))}
    }
    let (x,y)=match(a,b){
        (VmValue::Integer(x),VmValue::Integer(y))=>(x as f64,y as f64),
        (VmValue::Integer(x),VmValue::Number(y))=>(x as f64,y),
        (VmValue::Number(x),VmValue::Integer(y))=>(x,y as f64),
        (VmValue::Number(x),VmValue::Number(y))=>(x,y),
        (x,y)=>return Err(fail(format!("{} 只支持数字：{} 与 {}",op,display(&x),display(&y))))
    };
    if (op=="DIV"||op=="MOD")&&y==0.0{return Err(fail(if op=="MOD"{"取模除数不能为零"}else{"除数不能为零"}))}
    let raw=match op{"SUB"=>x-y,"MUL"=>x*y,"DIV"=>x/y,"MOD"=>x%y,_=>return Err(fail("未知数值操作"))};
    let r=if op=="MOD"&&raw!=0.0&&((raw<0.0)!=(y<0.0)){raw+y}else{raw};
    if !r.is_finite(){return Err(fail("数值运算溢出"))}Ok(VmValue::Number(r))
}
fn cmp_integer_float(integer: i128, float: f64) -> std::cmp::Ordering {
    let lower = i128::MIN as f64;
    let upper = -(i128::MIN as f64);
    if float < lower { return std::cmp::Ordering::Greater; }
    if float >= upper { return std::cmp::Ordering::Less; }
    let truncated = float as i128;
    match integer.cmp(&truncated) {
        std::cmp::Ordering::Equal if float.fract() > 0.0 => std::cmp::Ordering::Less,
        std::cmp::Ordering::Equal if float.fract() < 0.0 => std::cmp::Ordering::Greater,
        other => other,
    }
}
fn values_equal(a:&VmValue,b:&VmValue)->bool{
    match (a,b) {
        (VmValue::Integer(x),VmValue::Number(y)) => cmp_integer_float(*x,*y).is_eq(),
        (VmValue::Number(x),VmValue::Integer(y)) => cmp_integer_float(*y,*x).is_eq(),
        (VmValue::List(xs),VmValue::List(ys)) =>
            xs.len()==ys.len() && xs.iter().zip(ys.iter()).all(|(x,y)|values_equal(x,y)),
        _ => a==b,
    }
}
fn compare(a:&VmValue,b:&VmValue,op:&str)->Result<bool,VmError>{
    let ordering = match (a,b) {
        (VmValue::Integer(x),VmValue::Integer(y)) => Some(x.cmp(y)),
        (VmValue::Integer(x),VmValue::Number(y)) => Some(cmp_integer_float(*x,*y)),
        (VmValue::Number(x),VmValue::Integer(y)) => Some(cmp_integer_float(*y,*x).reverse()),
        (VmValue::Number(x),VmValue::Number(y)) => x.partial_cmp(y),
        _ => None,
    };
    if op=="EQ" || op=="NE" {
        let equal = values_equal(a,b);
        return Ok(if op=="EQ" { equal } else { !equal });
    }
    let order = ordering.ok_or_else(||fail("大小比较只支持数字"))?;
    Ok(match op {
        "LT"=>order.is_lt(), "LE"=>!order.is_gt(),
        "GT"=>order.is_gt(), "GE"=>!order.is_lt(),
        _=>false,
    })
}
fn execute(code:&[Instruction])->Result<HashMap<String,VmValue>,VmError>{
    validate(code)?;let mut stack:Vec<VmValue>=Vec::new();let mut globals=HashMap::new();let mut locals=HashMap::new();let mut frames:Vec<Frame>=Vec::new();let mut pc=0usize;
    while pc<code.len(){
        let row=&code[pc];let op=row[0].as_str().unwrap();let args=&row[1..];
        match op{
            "PUSH_CONST"=>stack.push(parse_constant(&args[0])?),
            "MAKE_LIST"=>{let count=args[0].as_u64().unwrap() as usize;if count>stack.len(){return Err(fail("MAKE_LIST 栈下溢"))}let values=stack.split_off(stack.len()-count);stack.push(VmValue::List(values));}
            "GET_INDEX"=>{let index=stack.pop().ok_or_else(||fail("GET_INDEX 栈下溢"))?;let target=stack.pop().ok_or_else(||fail("GET_INDEX 栈下溢"))?;match(target,index){(VmValue::List(items),VmValue::Integer(i))=>{let len=items.len() as i128;let adjusted=if i<0{len+i}else{i};if adjusted<0||adjusted>=len{return Err(fail("列表索引越界"))}stack.push(items[adjusted as usize].clone())},(VmValue::List(_),_)=>return Err(fail("列表索引必须为整数")),_=>return Err(fail("GET_INDEX 只支持列表"))}}
            "SET_INDEX"=>{let value=stack.pop().ok_or_else(||fail("SET_INDEX 栈下溢"))?;let index=stack.pop().ok_or_else(||fail("SET_INDEX 栈下溢"))?;let mut target=stack.pop().ok_or_else(||fail("SET_INDEX 栈下溢"))?;match(&mut target,index){(VmValue::List(items),VmValue::Integer(i))=>{let len=items.len() as i128;let adjusted=if i<0{len+i}else{i};if adjusted<0||adjusted>=len{return Err(fail("列表索引越界"))}items[adjusted as usize]=value;},(VmValue::List(_),_)=>return Err(fail("列表索引必须为整数")),_=>return Err(fail("SET_INDEX 只支持列表"))}stack.push(target);}
            "LOAD_NAME"=>{let n=args[0].as_str().unwrap();let v=locals.get(n).or_else(||globals.get(n)).cloned().ok_or_else(||fail(format!("变量尚未定义：{}",n)))?;stack.push(v)}
            "STORE_NAME"=>{let v=stack.pop().ok_or_else(||fail("STORE_NAME 栈下溢"))?;let n=args[0].as_str().unwrap().to_owned();if frames.is_empty(){globals.insert(n,v);}else{locals.insert(n,v);}}
            "NEG"|"NOT"=>{let v=stack.pop().ok_or_else(||fail("一元运算栈下溢"))?;let result=match(op,v){("NEG",VmValue::Integer(x))=>VmValue::Integer(x.checked_neg().ok_or_else(||fail("整数取负溢出"))?),("NEG",VmValue::Number(x))=>{let n=-x;if !n.is_finite(){return Err(fail("负号运算溢出"))}VmValue::Number(n)},("NOT",VmValue::Boolean(x))=>VmValue::Boolean(!x),("NEG",_)=>return Err(fail("NEG 只支持数字")),("NOT",_)=>return Err(fail("NOT 只支持布尔值")),_=>return Err(fail("未知一元运算"))};stack.push(result)}
            "ADD"|"SUB"|"MUL"|"DIV"|"MOD"=>{let b=stack.pop().ok_or_else(||fail("算术栈下溢"))?;let a=stack.pop().ok_or_else(||fail("算术栈下溢"))?;stack.push(if op=="ADD"{add(a,b)?}else{numeric(a,b,op)?})}
            "EQ"|"NE"|"LT"|"LE"|"GT"|"GE"=>{let b=stack.pop().ok_or_else(||fail("比较栈下溢"))?;let a=stack.pop().ok_or_else(||fail("比较栈下溢"))?;stack.push(VmValue::Boolean(compare(&a,&b,op)?))}
            "JUMP"=>{pc=args[0].as_u64().unwrap() as usize;continue}
            "JUMP_IF_FALSE"=>{let c=stack.pop().ok_or_else(||fail("条件栈下溢"))?;match c{VmValue::Boolean(false)=>{pc=args[0].as_u64().unwrap() as usize;continue},VmValue::Boolean(true)=>{},_=>return Err(fail("条件跳转需要布尔值"))}}
            "CALL"=>{let target=args[0].as_u64().unwrap() as usize;let params=args[1].as_array().unwrap();let mut values=Vec::new();for _ in params{values.push(stack.pop().ok_or_else(||fail("CALL 参数栈下溢"))?)}values.reverse();frames.push(Frame{return_pc:pc+1,locals});locals=HashMap::new();for (p,v) in params.iter().zip(values){locals.insert(p.as_str().unwrap().to_owned(),v);}pc=target;continue}
            "RETURN"=>{let v=stack.pop().ok_or_else(||fail("RETURN 栈下溢"))?;let frame=frames.pop().ok_or_else(||fail("RETURN 不在函数调用中"))?;locals=frame.locals;pc=frame.return_pc;stack.push(v);continue}
            "PRINT"=>{let v=stack.pop().ok_or_else(||fail("PRINT 栈下溢"))?;println!("{}",display(&v))}
            "HALT"=>return Ok(globals),
            _=>return Err(fail(format!("未知操作码：{}",op)))
        }pc+=1;
    }Err(fail("字节码缺少 HALT"))
}
fn run_file(path:&str)->Result<(),VmError>{
    let s=fs::read_to_string(path).map_err(|e|fail(format!("无法读取字节码：{}",e)))?;
    let a:Value=serde_json::from_str(&s).map_err(|e|fail(format!("JSON 格式错误：{}",e)))?;
    if a.get("format").and_then(Value::as_str)!=Some("ZHBC"){return Err(fail("不支持的字节码格式"))}
    if a.get("version").and_then(Value::as_u64)!=Some(1){return Err(fail("不支持的字节码版本"))}
    let rows=a.get("instructions").and_then(Value::as_array).ok_or_else(||fail("instructions 必须是数组"))?;
    let code=rows.iter().map(|x|x.as_array().cloned().ok_or_else(||fail("指令必须是数组"))).collect::<Result<Vec<_>,_>>()?;
    execute(&code)?;Ok(())
}
fn run_container(path:&str)->Result<(),VmError>{
    let source=Path::new(path).canonicalize().map_err(|e|fail(format!("无法定位字节码文件：{}",e)))?;
    if !source.is_file(){return Err(fail("字节码路径不是普通文件"))}
    let configured=env::var("ZHONG_CONTAINER_ENGINE").unwrap_or_default();
    let candidates:Vec<&str>=if configured.is_empty(){vec!["podman","docker"]}else{vec![configured.as_str()]};
    let mut selected=None;for c in candidates{if Command::new(c).arg("--version").output().map(|o|o.status.success()).unwrap_or(false){selected=Some(c.to_owned());break}}
    let engine=selected.ok_or_else(||fail("容器模式需要 Podman 或 Docker；原生模式不需要容器引擎"))?;
    let mount=format!("type=bind,src={},dst=/input/program.zhbc.json,readonly",source.display());
    let status=Command::new(&engine).args(["run","--rm","--network","none","--read-only","--cap-drop=ALL","--security-opt=no-new-privileges","--memory=128m","--cpus=1","--pids-limit=32","--mount"]).arg(mount).args(["zhong-vm:local","/input/program.zhbc.json"]).status().map_err(|e|fail(format!("无法启动容器引擎：{}",e)))?;
    if !status.success(){return Err(fail(format!("容器执行失败：{}",status)))}Ok(())
}
fn main(){
    let a:Vec<String>=env::args().collect();
    if a.len()==2&&(a[1]=="--help"||a[1]=="-h"){println!("用法：zhong-vm [--native|--container] <ZHBC文件>");process::exit(0)}
    let(mode,path)=match a.as_slice(){[_,p]=>("native",p.as_str()),[_,f,p]if f=="--native"=>("native",p.as_str()),[_,f,p]if f=="--container"=>("container",p.as_str()),_=>{eprintln!("用法：zhong-vm [--native|--container] <ZHBC文件>");process::exit(2)}};
    let result=if mode=="container"{run_container(path)}else{run_file(path)};
    if let Err(e)=result{eprintln!("运行错误：{}",e.0);process::exit(1)}
}
#[cfg(test)]
mod tests{
 use super::*;
 fn row(v:Vec<Value>)->Instruction{v} fn s(x:&str)->Value{Value::String(x.into())}
 #[test]fn list_assignment_uses_value_semantics(){
   let p=vec![
     row(vec![s("PUSH_CONST"),Value::from(1)]),
     row(vec![s("MAKE_LIST"),Value::from(1)]),
     row(vec![s("STORE_NAME"),s("原列表")]),
     row(vec![s("LOAD_NAME"),s("原列表")]),
     row(vec![s("STORE_NAME"),s("副本")]),
     row(vec![s("LOAD_NAME"),s("副本")]),
     row(vec![s("PUSH_CONST"),Value::from(0)]),
     row(vec![s("PUSH_CONST"),Value::from(9)]),
     row(vec![s("SET_INDEX")]),
     row(vec![s("STORE_NAME"),s("副本")]),
     row(vec![s("HALT")])
   ];
   let result=execute(&p).unwrap();
   assert_eq!(result.get("原列表"),Some(&VmValue::List(vec![VmValue::Integer(1)])));
   assert_eq!(result.get("副本"),Some(&VmValue::List(vec![VmValue::Integer(9)])));
 }
 #[test]fn nested_list_loads_are_deep_clones(){
   let p=vec![
     row(vec![s("PUSH_CONST"),Value::from(2)]),
     row(vec![s("MAKE_LIST"),Value::from(1)]),
     row(vec![s("MAKE_LIST"),Value::from(1)]),
     row(vec![s("STORE_NAME"),s("原列表")]),
     row(vec![s("LOAD_NAME"),s("原列表")]),
     row(vec![s("STORE_NAME"),s("副本")]),
     row(vec![s("LOAD_NAME"),s("副本")]),
     row(vec![s("PUSH_CONST"),Value::from(0)]),
     row(vec![s("GET_INDEX")]),
     row(vec![s("STORE_NAME"),s("内层")]),
     row(vec![s("LOAD_NAME"),s("内层")]),
     row(vec![s("PUSH_CONST"),Value::from(0)]),
     row(vec![s("PUSH_CONST"),Value::from(8)]),
     row(vec![s("SET_INDEX")]),
     row(vec![s("STORE_NAME"),s("内层")]),
     row(vec![s("HALT")])
   ];
   let result=execute(&p).unwrap();
   let original=VmValue::List(vec![VmValue::List(vec![VmValue::Integer(2)])]);
   assert_eq!(result.get("原列表"),Some(&original));
   assert_eq!(result.get("副本"),Some(&original));
   assert_eq!(result.get("内层"),Some(&VmValue::List(vec![VmValue::Integer(8)])));
 }
 #[test]fn list_make_get_set(){
   let p=vec![
     row(vec![s("PUSH_CONST"),Value::from(1)]),
     row(vec![s("PUSH_CONST"),Value::from(2)]),
     row(vec![s("MAKE_LIST"),Value::from(2)]),
     row(vec![s("STORE_NAME"),s("数组")]),
     row(vec![s("LOAD_NAME"),s("数组")]),
     row(vec![s("PUSH_CONST"),Value::from(1)]),
     row(vec![s("PUSH_CONST"),Value::from(7)]),
     row(vec![s("SET_INDEX")]),
     row(vec![s("STORE_NAME"),s("数组")]),
     row(vec![s("LOAD_NAME"),s("数组")]),
     row(vec![s("PUSH_CONST"),Value::from(1)]),
     row(vec![s("GET_INDEX")]),
     row(vec![s("STORE_NAME"),s("结果")]),
     row(vec![s("HALT")])
   ];
   let result=execute(&p).unwrap();
   assert_eq!(result.get("结果"),Some(&VmValue::Integer(7)));
   assert_eq!(result.get("数组"),Some(&VmValue::List(vec![VmValue::Integer(1),VmValue::Integer(7)])));
 }
 #[test]fn list_index_out_of_range(){
   let p=vec![row(vec![s("PUSH_CONST"),Value::from(1)]),row(vec![s("MAKE_LIST"),Value::from(1)]),row(vec![s("PUSH_CONST"),Value::from(3)]),row(vec![s("GET_INDEX")]),row(vec![s("PRINT")]),row(vec![s("HALT")])];
   assert!(execute(&p).unwrap_err().0.contains("列表索引越界"));
 }
 #[test]fn unary_opcodes_execute(){
   let p=vec![
     row(vec![s("PUSH_CONST"),Value::from(3)]),
     row(vec![s("NEG")]),
     row(vec![s("STORE_NAME"),s("负数")]),
     row(vec![s("PUSH_CONST"),Value::Bool(false)]),
     row(vec![s("NOT")]),
     row(vec![s("STORE_NAME"),s("取反")]),
     row(vec![s("HALT")])
   ];
   let result=execute(&p).unwrap();
   assert_eq!(result.get("负数"),Some(&VmValue::Integer(-3)));
   assert_eq!(result.get("取反"),Some(&VmValue::Boolean(true)));
 }
 #[test]fn mixed_numeric_comparisons_match_python_exactly(){
   assert!(compare(&VmValue::Integer(1),&VmValue::Number(1.0),"EQ").unwrap());
   assert!(compare(&VmValue::Integer(1),&VmValue::Number(1.5),"LT").unwrap());
   assert!(compare(&VmValue::Integer(9007199254740993),&VmValue::Number(9007199254740992.0),"GT").unwrap());
 }
 #[test]fn integer_float_comparison_handles_i128_boundaries(){
   let upper=-(i128::MIN as f64);
   assert_eq!(cmp_integer_float(i128::MIN,i128::MIN as f64),std::cmp::Ordering::Equal);
   assert_eq!(cmp_integer_float(i128::MAX,upper),std::cmp::Ordering::Less);
   assert_eq!(cmp_integer_float(0,-0.5),std::cmp::Ordering::Greater);
   assert_eq!(cmp_integer_float(0,0.5),std::cmp::Ordering::Less);
 }
 #[test]fn rejects_duplicate_call_parameter_names(){
   let code=vec![
     row(vec![s("CALL"),Value::from(2),Value::Array(vec![s("x"),s("x")])]),
     row(vec![s("HALT")]),
     row(vec![s("PUSH_CONST"),Value::from(1)]),
     row(vec![s("RETURN")]),
     row(vec![s("HALT")]),
   ];
   assert!(validate(&code).unwrap_err().0.contains("重复"));
 }
 #[test]fn unicode_xid_identifiers_match_compiler_rules(){
   assert!(valid_name("变量"));
   assert!(valid_name("e\u{0301}"));
   assert!(valid_name("_内部2"));
   assert!(!valid_name("2变量"));
   assert!(!valid_name("e-变量"));
 }
 #[test]fn parses_integer_constants_through_i128_range(){
   let value:Value=serde_json::from_str("18446744073709551616").unwrap();
   assert_eq!(parse_constant(&value).unwrap(),VmValue::Integer(18446744073709551616i128));
   let too_large:Value=serde_json::from_str("170141183460469231731687303715884105728").unwrap();
   assert!(parse_constant(&too_large).unwrap_err().0.contains("i128"));
 }
 #[test]fn integer_addition_overflow_is_rejected(){
   assert!(add(VmValue::Integer(i128::MAX),VmValue::Integer(1)).unwrap_err().0.contains("溢出"));
 }
 #[test]fn minimum_integer_negation_overflow_is_rejected(){
   let minimum:Value=serde_json::from_str("-170141183460469231731687303715884105728").unwrap();
   let program=vec![
     row(vec![s("PUSH_CONST"),minimum]),
     row(vec![s("NEG")]),row(vec![s("PRINT")]),row(vec![s("HALT")])
   ];
   assert!(execute(&program).unwrap_err().0.contains("取负溢出"));
 }
 #[test]fn compound_push_constants_are_rejected(){
   let value=Value::Array(vec![Value::from(1)]);
   assert!(parse_constant(&value).is_err());
 }
 #[test]fn boolean_is_not_equal_to_integer_and_lists_compare_numeric_values(){
   assert!(!values_equal(&VmValue::Boolean(true),&VmValue::Integer(1)));
   assert!(values_equal(
     &VmValue::List(vec![VmValue::Integer(1)]),
     &VmValue::List(vec![VmValue::Number(1.0)])
   ));
 }
 #[test]fn mixed_integer_float_addition(){
   assert_eq!(add(VmValue::Integer(1),VmValue::Number(2.5)).unwrap(),VmValue::Number(3.5));
 }
 #[test]fn string_add(){assert_eq!(add(VmValue::String("中".into()),VmValue::String("文".into())).unwrap(),VmValue::String("中文".into()))}
 #[test]fn numeric_ops(){assert_eq!(numeric(VmValue::Integer(9),VmValue::Integer(4),"SUB").unwrap(),VmValue::Integer(5));assert_eq!(numeric(VmValue::Integer(3),VmValue::Integer(4),"MUL").unwrap(),VmValue::Integer(12));assert_eq!(numeric(VmValue::Integer(17),VmValue::Integer(5),"MOD").unwrap(),VmValue::Integer(2));assert_eq!(numeric(VmValue::Integer(-17),VmValue::Integer(5),"MOD").unwrap(),VmValue::Integer(3));assert!(numeric(VmValue::Integer(1),VmValue::Integer(0),"MOD").is_err());}
 #[test]fn rejects_unrepresentable_make_list_stack_effect(){
   let code=vec![
     row(vec![s("MAKE_LIST"),Value::from(u64::MAX)]),
     row(vec![s("HALT")])
   ];
   assert!(validate(&code).unwrap_err().0.contains("MAKE_LIST"));
 }
 #[test]fn rejects_jump_target_outside_platform_range(){
   let code=vec![
     row(vec![s("JUMP"),Value::from(u64::MAX)]),
     row(vec![s("HALT")])
   ];
   assert!(validate(&code).is_err());
 }

 #[test]fn function_call_returns_value(){
   let p=vec![row(vec![s("JUMP"),Value::from(5)]),row(vec![s("PUSH_CONST"),Value::from(7)]),row(vec![s("RETURN")]),row(vec![s("HALT")]),row(vec![s("HALT")]),row(vec![s("CALL"),Value::from(1),Value::Array(vec![])]),row(vec![s("STORE_NAME"),s("结果")]),row(vec![s("HALT")])];
   let result=execute(&p).unwrap();assert_eq!(result.get("结果"),Some(&VmValue::Integer(7)));
 }
 #[test]fn conditional_jump(){
   let p=vec![row(vec![s("PUSH_CONST"),Value::Bool(false)]),row(vec![s("JUMP_IF_FALSE"),Value::from(4)]),row(vec![s("PUSH_CONST"),Value::from(9)]),row(vec![s("PRINT")]),row(vec![s("HALT")])];
   assert!(validate(&p).is_ok());
 }
 #[test]fn rejects_stack_underflow(){let p=vec![row(vec![s("PRINT")]),row(vec![s("HALT")])];assert!(validate(&p).is_err())}
 #[test]fn rejects_function_control_flow_falling_into_halt(){
   let code=vec![
     row(vec![s("CALL"),Value::from(3),Value::Array(vec![])]),
     row(vec![s("STORE_NAME"),s("结果")]),
     row(vec![s("JUMP"),Value::from(5)]),
     row(vec![s("JUMP"),Value::from(4)]),
     row(vec![s("JUMP"),Value::from(5)]),
     row(vec![s("HALT")]),
   ];
   assert!(validate(&code).unwrap_err().0.contains("函数控制流"));
 }
 #[test]fn rejects_return_from_main_control_flow(){
   let code=vec![
     row(vec![s("PUSH_CONST"),Value::from(1)]),
     row(vec![s("RETURN")]),
     row(vec![s("HALT")]),
   ];
   assert!(validate(&code).unwrap_err().0.contains("主程序控制流"));
 }
}
