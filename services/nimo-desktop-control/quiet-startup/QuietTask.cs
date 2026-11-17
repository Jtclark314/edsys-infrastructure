using System;
using System.Diagnostics;
using System.IO;
using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;
using System.Xml;
using Microsoft.Win32.SafeHandles;

// Compile as a Windows application: the launcher never allocates a console.
internal static class QuietTask
{
    private static readonly object LogLock = new object();
    private static string logPath;

    [StructLayout(LayoutKind.Sequential)]
    private struct BasicLimits
    {
        public long ProcessTime, JobTime;
        public uint Flags;
        public UIntPtr MinimumWorkingSet, MaximumWorkingSet;
        public uint ActiveProcessLimit;
        public UIntPtr Affinity;
        public uint PriorityClass, SchedulingClass;
    }
    [StructLayout(LayoutKind.Sequential)]
    private struct IoCounters
    {
        public ulong ReadOperations, WriteOperations, OtherOperations, ReadBytes, WriteBytes, OtherBytes;
    }
    [StructLayout(LayoutKind.Sequential)]
    private struct ExtendedLimits
    {
        public BasicLimits Basic;
        public IoCounters Io;
        public UIntPtr ProcessMemory, JobMemory, PeakProcessMemory, PeakJobMemory;
    }
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    private static extern SafeFileHandle CreateJobObject(IntPtr attributes, string name);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool SetInformationJobObject(SafeFileHandle job, int infoClass, ref ExtendedLimits info, uint size);
    [DllImport("kernel32.dll", SetLastError = true)]
    private static extern bool AssignProcessToJobObject(SafeFileHandle job, IntPtr process);

    private static SafeFileHandle CreateChildJob()
    {
        var handle = CreateJobObject(IntPtr.Zero, null);
        if (handle.IsInvalid) throw new Win32Exception(Marshal.GetLastWin32Error());
        var limits = new ExtendedLimits();
        limits.Basic.Flags = 0x2000; // JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if (!SetInformationJobObject(handle, 9, ref limits, (uint)Marshal.SizeOf(limits)))
        {
            int error = Marshal.GetLastWin32Error();
            handle.Dispose();
            throw new Win32Exception(error);
        }
        return handle;
    }

    private static void Log(string kind, string message)
    {
        lock (LogLock)
        {
            if (File.Exists(logPath) && new FileInfo(logPath).Length > 2 * 1024 * 1024)
            {
                string previous = logPath + ".previous";
                if (File.Exists(previous)) File.Delete(previous);
                File.Move(logPath, previous);
            }
            File.AppendAllText(logPath, DateTimeOffset.Now.ToString("o") + " " + kind + " " + message + Environment.NewLine, new UTF8Encoding(false));
        }
    }

    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            if (args.Length != 1 || !Path.IsPathRooted(args[0])) return 125;
            string configPath = Path.GetFullPath(args[0]);
            logPath = Path.ChangeExtension(configPath, ".log");
            var settings = new XmlReaderSettings { DtdProcessing = DtdProcessing.Prohibit, XmlResolver = null };
            var config = new XmlDocument { XmlResolver = null };
            using (var reader = XmlReader.Create(configPath, settings)) config.Load(reader);
            var job = config.DocumentElement;
            string executable = Environment.ExpandEnvironmentVariables(job["Executable"].InnerText);
            string arguments = job["Arguments"].InnerText;
            string directory = Environment.ExpandEnvironmentVariables(job["WorkingDirectory"].InnerText);
            if (!Path.IsPathRooted(executable) || !File.Exists(executable)) throw new FileNotFoundException("The configured executable is unavailable.");
            if (String.IsNullOrEmpty(directory)) directory = Environment.SystemDirectory;
            Log("launcher", "starting");
            using (var processTree = CreateChildJob())
            using (var child = new Process())
            {
                child.StartInfo = new ProcessStartInfo(executable, arguments)
                {
                    WorkingDirectory = directory,
                    UseShellExecute = false,
                    CreateNoWindow = true,
                    RedirectStandardOutput = true,
                    RedirectStandardError = true,
                    RedirectStandardInput = true
                };
                child.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e) { if (e.Data != null) Log("stdout", e.Data); };
                child.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e) { if (e.Data != null) Log("stderr", e.Data); };
                child.Start();
                if (!AssignProcessToJobObject(processTree, child.Handle) && !child.HasExited)
                {
                    int error = Marshal.GetLastWin32Error();
                    child.Kill();
                    child.WaitForExit();
                    throw new Win32Exception(error);
                }
                Log("launcher", "child pid=" + child.Id);
                child.StandardInput.Close();
                child.BeginOutputReadLine();
                child.BeginErrorReadLine();
                child.WaitForExit();
                int code = child.ExitCode;
                Log("launcher", "exit=" + code);
                return code;
            }
        }
        catch (Exception error)
        {
            try { if (logPath != null) Log("launcher-error", error.GetType().Name + ": " + error.Message); } catch { }
            return 125;
        }
    }
}
