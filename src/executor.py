import subprocess
import os
def run_command(command: str, timeout: int=None):
    try:
        proc = subprocess.Popen(command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, preexec_fn=os.setsid)
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
            return (proc.returncode == 0, stdout or "", stderr or "", proc.returncode, False)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), 9)
            except Exception:
                proc.kill()
            return (False, "", f"timeout after {timeout}s", None, True)
    except Exception as e:
        return (False, "", str(e), None, False)
