import json
import sys
# 一些辅助函数，用于指令解析和溢出检测等

def get_ra(inst):  # 获取ra(指令左边的寄存器)的索引
    return inst[1] // 16


def get_rb(inst):  # 获取rb(指令右边的寄存器)的索引
    return inst[1] % 16


def overflow(x):  
    # 利用了python无限精度整数的特性，只根据结果就可以检测是否溢出
    # 而不需要根据运算类型特殊处理
    if x > (2 ** 63 - 1)or x < -2 ** 63:
        return 1
    else:
        return 0


def bit_to_int(inst, index):  # 注意符号
    byte_list = inst[index: index + 8]
    return int.from_bytes(bytes(byte_list), byteorder='little', signed=True)
    


class Simulator:
    def __init__(self):
        self.CC = {  # 条件码
            "ZF": 1,  # 0
            "SF": 0,  # <0
            "OF": 0  # 溢出
        }
        self.REG = [0] * 16  # 寄存器
        self.MEM = {}
        self.PC = 0
        self.STAT = 1  # 状态码

    def loading(self, fileline):
        for line in fileline:
            codepart = line.split('|')[0].strip()

            if not codepart or ':' not in codepart:
                continue
            parts = codepart.split(':')
            addstr = parts[0].strip()
            instruction_hex = parts[1].strip()

            if not instruction_hex:
                continue

            current_addr = int(addstr, 16)
            for i in range(0, len(instruction_hex), 2):
                byte_hex = instruction_hex[i:i + 2]
                byte_val = int(byte_hex, 16)
                self.MEM[current_addr] = byte_val  # key是整数
                current_addr += 1

    def fetch(self):  # 取指:从test目录下的.yo文件中根据PC读取指令，返回该指令的一个机器码列表（涉及文件操作
        if self.PC not in self.MEM:
            return [0x00]

        byte0 = self.MEM[self.PC]
        icode = (byte0 >> 4) & 0xF
        length = 1

        if icode in [0x1, 0x0, 0x9]:
            length = 1
        elif icode in [0x2, 0x6, 0xA, 0xB]:
            length = 2
        elif icode in [0x7, 0x8]:
            length = 9
        elif icode in [0x3, 0x4, 0x5]:
            length = 10

        inst_byte = []

        for i in range(length):
            val = self.MEM.get(self.PC + i, 0)
            inst_byte.append(val)

        return inst_byte

    def read_mem(self, addr):
        byte_list = []
        for i in range(8):
            byte_list.append(self.MEM.get(addr + i, 0))
        return int.from_bytes(bytes(byte_list), byteorder='little', signed=True)

    def write_mem(self, addr, val):
        val = val & 0xFFFFFFFFFFFFFFFF
        byte_list = val.to_bytes(8, byteorder='little', signed=False)
        for i in range(8):
            self.MEM[addr + i] = byte_list[i]

    def set_CC(self, rb):  # 设置条件码
        if overflow(self.REG[rb]):  # 溢出处理
            self.REG[rb] &= 0xffffffffffffffff
            self.CC["OF"] = 1
        else:
            self.CC["OF"] = 0
        self.CC["ZF"] = 1 if self.REG[rb] == 0 else 0
        self.CC["SF"] = 1 if self.REG[rb] < 0 else 0


    #把译码、执行、访存、写回和PC更新写在一个方法里面，
    def execute(self, inst):  # 执行(+译码)：核心部分根据fetch方法返回的机器码列表执行相应的指令,更新各个属性的值（包括PC、MEM等）
        if inst[0] == 0x00:  # halt
            self.STAT = 2 #注意这时程序应该停止因此PC不更新
        elif inst[0] == 0x10:  # nop
            self.PC += 1 #直接PC+1
        elif inst[0] == 0x20:  # rrmovq
            self.REG[get_rb(inst)] = self.REG[get_ra(inst)] #rb=ra
            self.PC += 2 #更新PC
        elif  inst[0] == 0x30:  # irmovq
            V = bit_to_int(inst, 2) #立即数
            self.REG[get_rb(inst)] = V #rb=V
            self.PC += 10#更新PC
        elif  inst[0] == 0x40:  # rmmovq
            D = bit_to_int(inst, 2) #地址
            self.write_mem(self.REG[get_rb(inst)] + D, self.REG[get_ra(inst)]) #D(rb)=ra
            self.PC += 10 #更新PC
        elif  inst[0] == 0x50:  # mrmovq
            D = bit_to_int(inst, 2) #地址
            self.REG[get_ra(inst)] = self.read_mem(self.REG[get_rb(inst)] + D) #ra=D(rb)
            self.PC += 10 
        elif  inst[0] == 0x60:  # addq
            self.REG[get_rb(inst)] += self.REG[get_ra(inst)] #rb+=ra
            self.set_CC(get_rb(inst)) #设置条件码
            self.PC += 2
        elif  inst[0] == 0x61:  # subq
            self.REG[get_rb(inst)] -= self.REG[get_ra(inst)] #rb-=ra
            self.set_CC(get_rb(inst))
            self.PC += 2
        elif  inst[0] == 0x62:  # andq
            self.REG[get_rb(inst)] &= self.REG[get_ra(inst)] #rb&=ra
            self.set_CC(get_rb(inst))
            self.PC += 2
        elif  inst[0] == 0x63:  # xorq
            self.REG[get_rb(inst)] ^= self.REG[get_ra(inst)] #rb^=ra
            self.set_CC(get_rb(inst))
            self.PC += 2
        elif  inst[0] == 0x70:  # jmp
            self.PC = bit_to_int(inst, 1)#条件条件跳转
        elif  inst[0] == 0x71:  # jle
            if self.CC["ZF"]==1 or self.CC["SF"]!=self.CC["OF"]:#根据条件码判断是否跳转
                self.PC = bit_to_int(inst, 1)#若跳转PC更新为目标地址
            else:
                self.PC += 9 #若不跳转则PC+9
        elif  inst[0] == 0x72:  # jl
            if self.CC["SF"]!=self.CC["OF"]:
                self.PC = bit_to_int(inst, 1)
            else:
                self.PC += 9
        elif  inst[0] == 0x73:  # je
            if self.CC["ZF"]==1:
                self.PC = bit_to_int(inst, 1)
            else:
                self.PC += 9
        elif  inst[0] == 0x74:  # jne
            if self.CC["ZF"] == 0:
                self.PC = bit_to_int(inst, 1)
            else:
                self.PC += 9
        elif  inst[0] == 0x75:  # jge
            if self.CC["ZF"] or self.CC["SF"] ==self.CC["OF"]:
                self.PC = bit_to_int(inst, 1)
            else:
                self.PC += 9
        elif  inst[0] == 0x76:  # jg
            if self.CC["SF"] == self.CC["OF"]:
                self.PC = bit_to_int(inst, 1)
            else:
                self.PC += 9
        elif  inst[0] == 0x21:  # cmovle 条件传送
            if self.CC["ZF"]==1 or self.CC["SF"]!=self.CC["OF"]:# 根据条件码判断是否mov
                self.REG[get_rb(inst)] = self.REG[get_ra(inst)] #条件成立,mov
            self.PC += 2
        elif  inst[0] == 0x22:  # cmovl
            if self.CC["SF"]!=self.CC["OF"]:
                self.REG[get_rb(inst)] = self.REG[get_ra(inst)]
            self.PC += 2
        elif  inst[0] == 0x23:  # comve
            if self.CC["ZF"]==1:
                self.REG[get_rb(inst)] = self.REG[get_ra(inst)]
            self.PC += 2
        elif  inst[0] == 0x24:  # cmovne
            if self.CC["ZF"] == 0:
                self.REG[get_rb(inst)] = self.REG[get_ra(inst)]
            self.PC += 2
        elif  inst[0] == 0x25:  # cmovge
            if self.CC["ZF"] or self.CC["SF"] == self:
                self.REG[get_rb(inst)] = self.REG[get_ra(inst)]
            self.PC += 2
        elif  inst[0] == 0x26:  # cmovg
            if self.CC["SF"] == self.CC["OF"]:
                self.REG[get_rb(inst)] = self.REG[get_ra(inst)]
            self.PC += 2
        elif  inst[0] == 0x80:  # call
            self.REG[4] -= 8 #rsp-8,压栈
            self.write_mem(self.REG[4], self.PC + 9)#存入返回地址到栈中
            self.PC = bit_to_int(inst, 1)#更新PC为目标地址
        elif  inst[0] == 0x90:  # ret
            self.PC = self.read_mem(self.REG[4]) #读出返回地址给PC
            self.REG[4] += 8 #rsp+8,弹栈
        elif  inst[0] == 0xa0:  # pushq
            self.REG[4] -= 8 #正常先减8，再把数据存入
            if self.REG[4]<0:
                self.STAT=3 #rsp-8后小于0了，遇到非法地址，设置状态码为3
            else:
                if get_ra(inst)==4:#！！！罕见 pushq %rsp！！！， push %rsp时压入的是rsp原来的值，这时应该把rsp之前的值压栈，由于前面有一次减8，所以这里有一个加8
                    self.write_mem(self.REG[4], self.REG[4]+8)
                else:
                    self.write_mem(self.REG[4], self.REG[get_ra(inst)]) #正常情况
                self.PC += 2
        elif  inst[0] == 0xb0:  # popq
            self.REG[get_ra(inst)] = self.read_mem(self.REG[4])
            # 栈外数据不清理
            if(get_ra(inst)!=4):  #！！！依旧罕见 popq %rsp！！！ ，pop %rsp时赋值后不加8 
                self.REG[4] += 8
            self.PC += 2

        else:
            self.STAT = 4  # 无效指令,这个别的组似乎没考虑，测试文件也没有进行测试，可以提一下

    REG_NAME = [
        "rax", "rcx", "rdx", "rbx",
        "rsp", "rbp", "rsi", "rdi",
        "r8", "r9", "r10", "r11",
        "r12", "r13", "r14"#注意Y86-64没有r15啊啊啊
    ]

    def state(self):  # 返回一个字典，包含各个属性的信息

        cc = {"OF": self.CC["OF"],
              "SF": self.CC["SF"],
              "ZF": self.CC["ZF"]}

        reg_dict = {self.REG_NAME[i]: int(self.REG[i])
                    for i in range(15)}

        mem_out = {}
        all_addrs = set()
        for addr in self.MEM.keys():
            base_addr = addr - (addr % 8)
            all_addrs.add(base_addr)

        for addr in sorted(all_addrs):
            val = self.read_mem(addr)
            if val != 0:
                mem_out[str(addr)] = val

        return {"PC": self.PC,
                "REG": reg_dict,
                "MEM": mem_out,
                "CC": cc,
                "STAT": self.STAT}


if __name__ == "__main__": # 主程序：读取输入文件，创建Simulator对象，循环调用fetch和execute方法，记录每个状态并输出为JSON格式
    yo_lines = sys.stdin.read().splitlines()
    cpu = Simulator()
    cpu.loading(yo_lines)

    log = []
    while cpu.STAT == 1:
        inst = cpu.fetch()
        cpu.execute(inst)
        log.append(cpu.state())

    json.dump(log, sys.stdout, indent=4, ensure_ascii=False)