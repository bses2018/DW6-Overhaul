// Headless Ghidra script: ensure functions exist at the given addresses, then
// print their decompilation (and disassembly) to <out_file>.
// Usage: analyzeHeadless <proj_dir> <proj_name> -process DW6_WIN.exe -noanalysis
//          -scriptPath tools/ghidra -postScript DecompAt.java <out_file> 0x4016d0 [0x...]
//@category DW6

import ghidra.app.cmd.function.CreateFunctionCmd;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.*;
import java.io.*;

public class DecompAt extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        try (PrintWriter w = new PrintWriter(new FileWriter(args[0]))) {
            for (int i = 1; i < args.length; i++) {
                Address a = toAddr(args[i]);
                if (getInstructionAt(a) == null) disassemble(a);
                Function f = getFunctionAt(a);
                if (f == null) {
                    new CreateFunctionCmd(a).applyTo(currentProgram, monitor);
                    f = getFunctionAt(a);
                }
                w.println("// ==== " + args[i] + (f == null ? " (no function)" : " " + f.getName()));
                if (f == null) continue;
                DecompileResults r = di.decompileFunction(f, 120, monitor);
                w.println(r.decompileCompleted() ? r.getDecompiledFunction().getC() : "// decompile failed");
                w.println("// ---- disassembly");
                InstructionIterator it = currentProgram.getListing().getInstructions(f.getBody(), true);
                while (it.hasNext()) {
                    Instruction ins = it.next();
                    w.println(ins.getAddress() + "  " + ins);
                }
            }
        }
        di.dispose();
    }
}
