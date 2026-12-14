using System;
using System.IO;
using System.Runtime.InteropServices;
public class AnkiPythonHost {
 [DllImport("kernel32.dll", CharSet=CharSet.Unicode)] static extern bool SetDllDirectory(string path);
 [DllImport("python313.dll", CallingConvention=CallingConvention.Cdecl, CharSet=CharSet.Unicode)] static extern void Py_SetPath(string path);
 [DllImport("python313.dll", CallingConvention=CallingConvention.Cdecl)] static extern void Py_Initialize();
 [DllImport("python313.dll", CallingConvention=CallingConvention.Cdecl)] static extern int PyRun_SimpleString(byte[] command);
 static string FindAnkiDir() {
  string[] candidates = new[] {
   Environment.GetEnvironmentVariable("ANKI_DIR"),
   @"C:\Program Files\Anki",
   Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "Anki"),
  };
  foreach (string dir in candidates) {
   if (!string.IsNullOrEmpty(dir) && File.Exists(Path.Combine(dir, "python313.dll"))) return dir;
  }
  throw new DirectoryNotFoundException("Could not locate Anki's python313.dll; set ANKI_DIR.");
 }
 public static int Main(string[] args) {
  string ankiDir = FindAnkiDir();
  Environment.SetEnvironmentVariable("ANKI_DIR", ankiDir);
  SetDllDirectory(ankiDir);
  Py_SetPath(Path.Combine(ankiDir, "python313.zip") + ";" + ankiDir + ";" + Path.Combine(ankiDir, "app_packages") + ";" + Environment.CurrentDirectory);
  Environment.SetEnvironmentVariable("ADF_QA_SCRIPT", args[0]);
  Py_Initialize();
  return PyRun_SimpleString(System.Text.Encoding.UTF8.GetBytes("import os; exec(compile(open(os.environ['ADF_QA_SCRIPT'], encoding='utf-8-sig').read(), os.environ['ADF_QA_SCRIPT'], 'exec'))\n\0"));
 }
}
