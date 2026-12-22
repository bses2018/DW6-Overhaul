// Headless Ghidra script: decompile every function to a single text file and
// write a string cross-reference index, for grep-driven reverse engineering.
// Usage: analyzeHeadless <proj_dir> <proj_name> -import <exe> -postScript DumpAll.java <out_dir>
//@category DW6

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.data.StringDataInstance;
import java.io.*;

public class DumpAll extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        File outDir = new File(args.length > 0 ? args[0] : ".");
        outDir.mkdirs();
        String base = currentProgram.getName().replaceAll("[^A-Za-z0-9_.-]", "_");

        // 1) strings + referencing functions
        try (PrintWriter sw = new PrintWriter(new FileWriter(new File(outDir, base + ".strings.txt")))) {
            DataIterator it = currentProgram.getListing().getDefinedData(true);
            while (it.hasNext() && !monitor.isCancelled()) {
                Data d = it.next();
                if (!d.hasStringValue()) continue;
                StringBuilder refs = new StringBuilder();
                for (Reference r : getReferencesTo(d.getAddress())) {
                    Function f = getFunctionContaining(r.getFromAddress());
                    refs.append(' ').append(r.getFromAddress());
                    if (f != null) refs.append('(').append(f.getEntryPoint()).append(')');
                }
                String v = StringDataInstance.getStringDataInstance(d).getStringValue();
                if (v == null) continue;
                sw.println(d.getAddress() + "\t" + v.replace("\n", "\\n").replace("\r", "\\r") + "\t" + refs);
            }
        }

        // 2) decompile all functions
        DecompInterface di = new DecompInterface();
        di.openProgram(currentProgram);
        try (PrintWriter w = new PrintWriter(new BufferedWriter(new FileWriter(new File(outDir, base + ".decomp.c"))))) {
            FunctionIterator fi = currentProgram.getFunctionManager().getFunctions(true);
            int n = 0;
            while (fi.hasNext() && !monitor.isCancelled()) {
                Function f = fi.next();
                w.println("// ==== FUNCTION " + f.getEntryPoint() + " " + f.getName() + " size=" + f.getBody().getNumAddresses());
                DecompileResults r = di.decompileFunction(f, 60, monitor);
                if (r != null && r.decompileCompleted()) w.println(r.getDecompiledFunction().getC());
                else w.println("// decompile failed");
                if (++n % 500 == 0) println("decompiled " + n);
            }
        }
        di.dispose();
    }
}
