# Installing Kata Containers on Ubuntu 24.04 (x86_64)

> This document was written by AI agents, for AI agents.

## Prerequisites

- Ubuntu 24.04 LTS on x86_64
- Bare metal host (e.g., AWS `.metal` instance types like `m5zn.metal`) or VM with nested virtualization enabled
- Root/sudo access

## Remote installation via SSH

For AWS EC2 instances running Ubuntu AMIs, SSH as the `ubuntu` user:

```bash
ssh ubuntu@<ip-address>
```

If you get "Host key verification failed", add the host key first:

```bash
ssh-keyscan -H <ip-address> >> ~/.ssh/known_hosts
```

All commands below assume you are on the target machine (either via SSH or directly).

## Installation

### 1. Update system packages

```bash
sudo apt-get update && sudo apt-get upgrade -y
```

### 2. Install Kata Containers

Download and extract the Kata static release:

```bash
# Download the latest release (adjust version as needed)
KATA_VERSION="3.24.0"
tmpdir=$(mktemp -d)
cd "$tmpdir"
wget "https://github.com/kata-containers/kata-containers/releases/download/${KATA_VERSION}/kata-static-${KATA_VERSION}-amd64.tar.zst"

# Extract to temp dir, then move to /opt
tar --zstd -xf "kata-static-${KATA_VERSION}-amd64.tar.zst"
sudo mv opt/kata /opt/

# Cleanup
cd /
rm -rf "$tmpdir"
```

### 3. Install and configure containerd

```bash
# Install containerd
sudo apt-get install -y containerd

# Generate default config
sudo mkdir -p /etc/containerd
sudo containerd config default | sudo tee /etc/containerd/config.toml > /dev/null

# Add Kata runtime configurations
cat <<'EOF' | sudo tee -a /etc/containerd/config.toml

[plugins."io.containerd.grpc.v1.cri".containerd.runtimes.kata]
  runtime_type = "io.containerd.kata.v2"
  privileged_without_host_devices = true
  pod_annotations = ["io.katacontainers.*"]

[plugins."io.containerd.grpc.v1.cri".containerd.runtimes.kata-clh]
  runtime_type = "io.containerd.kata-clh.v2"
  privileged_without_host_devices = true
  pod_annotations = ["io.katacontainers.*"]

[plugins."io.containerd.grpc.v1.cri".containerd.runtimes.kata-fc]
  runtime_type = "io.containerd.kata-fc.v2"
  privileged_without_host_devices = true
  pod_annotations = ["io.katacontainers.*"]
EOF

# Link the kata shim binary
sudo ln -sf /opt/kata/bin/containerd-shim-kata-v2 /usr/local/bin/

# Restart containerd
sudo systemctl restart containerd
```

### 4. Verify installation

Check that Kata binaries were installed:

```bash
ls /opt/kata/bin/kata-runtime
```

If the file exists, installation succeeded. Then verify hardware compatibility:

```bash
sudo /opt/kata/bin/kata-runtime check
```

Expected output:
```
System is capable of running Kata Containers
```

Check containerd is running:

```bash
sudo systemctl status containerd
```

Should show `Active: active (running)`.

### 5. Test with a container

```bash
# Pull a test image
sudo ctr image pull docker.io/library/busybox:latest

# Show host kernel version
uname -r

# Run container with Kata runtime and show its kernel version
sudo ctr run --runtime io.containerd.kata.v2 --rm docker.io/library/busybox:latest test-kata uname -r
```

The container kernel version should differ from the host kernel (e.g., host shows `6.14.0-1015-aws`, container shows `6.12.47`). Different kernel versions confirm VM isolation is working.

## Usage

### Running containers

```bash
# Basic run
sudo ctr run --runtime io.containerd.kata.v2 --rm <image> <container-name> <command>

# Interactive shell
sudo ctr run --runtime io.containerd.kata.v2 --tty --rm docker.io/library/busybox:latest mybox sh
```

### Running with file I/O (bind mounts)

Kata containers can read input files and write output files via bind mounts. The container runs in a VM, with directories shared via virtio-fs.

```bash
# Create working directories
mkdir -p /tmp/kata-test/{input,output}

# Create a sample input file
echo '{"key": "value"}' > /tmp/kata-test/input/input.json

# Run container with bind mounts
sudo ctr run --runtime io.containerd.kata.v2 --rm \
  --mount type=bind,src=/tmp/kata-test/input,dst=/input,options=rbind:ro \
  --mount type=bind,src=/tmp/kata-test/output,dst=/output,options=rbind:rw \
  docker.io/library/busybox:latest kata-test \
  sh -c 'sha256sum /input/input.json | cut -d" " -f1 > /output/output.sha256 && \
         sha512sum /input/input.json | cut -d" " -f1 > /output/output.sha512'

# Verify output files were created
cat /tmp/kata-test/output/output.sha256
cat /tmp/kata-test/output/output.sha512
```

Mount options:
- `rbind:ro` - Read-only (for inputs)
- `rbind:rw` - Read-write (for outputs)

### Available hypervisors

| Hypervisor | Runtime | Config file |
|------------|---------|-------------|
| QEMU (default) | `io.containerd.kata.v2` | `configuration.toml` |
| Cloud Hypervisor | `io.containerd.kata-clh.v2` | `configuration-clh.toml` |
| Firecracker | `io.containerd.kata-fc.v2` | `configuration-fc.toml` |

Switch hypervisor:
```bash
sudo /opt/kata/bin/kata-manager -S <hypervisor-name>
```

List available hypervisors:
```bash
sudo /opt/kata/bin/kata-manager -L
```

## Multi-container workloads with nerdctl compose

nerdctl is a Docker-compatible CLI for containerd. It supports compose files and works with the existing Kata setup.

### Install nerdctl

```bash
NERDCTL_VERSION="2.0.2"
wget -q https://github.com/containerd/nerdctl/releases/download/v${NERDCTL_VERSION}/nerdctl-${NERDCTL_VERSION}-linux-amd64.tar.gz
sudo tar -xzf nerdctl-${NERDCTL_VERSION}-linux-amd64.tar.gz -C /usr/local/bin/
```

### Install CNI plugins (required for container networking)

```bash
CNI_VERSION="v1.5.1"
sudo mkdir -p /opt/cni/bin
wget -q https://github.com/containernetworking/plugins/releases/download/${CNI_VERSION}/cni-plugins-linux-amd64-${CNI_VERSION}.tgz
sudo tar -xzf cni-plugins-linux-amd64-${CNI_VERSION}.tgz -C /opt/cni/bin/
```

### Example compose file

Create `compose.yaml`:

```yaml
services:
  producer:
    image: docker.io/library/busybox:latest
    runtime: io.containerd.kata.v2
    command: sh -c "echo hello from producer > /shared/message.txt && echo producer done"
    volumes:
      - shared:/shared

  consumer:
    image: docker.io/library/busybox:latest
    runtime: io.containerd.kata.v2
    command: sh -c "sleep 2 && cat /shared/message.txt && echo consumer done"
    volumes:
      - shared:/shared
    depends_on:
      - producer

volumes:
  shared:
```

Each service with `runtime: io.containerd.kata.v2` runs in its own VM.

### Example: TCP between containers

Services can communicate over TCP using service names as hostnames:

```yaml
services:
  server:
    image: docker.io/library/busybox:latest
    runtime: io.containerd.kata.v2
    command: sh -c "echo hello | nc -w 10 -l -p 8080"

  client:
    image: docker.io/library/busybox:latest
    runtime: io.containerd.kata.v2
    command: sh -c "sleep 3 && nc -w 2 server 8080"
```

The `-w` flag sets a timeout in seconds - without it, busybox `nc` waits indefinitely and containers won't exit. The client uses hostname `server` (the service name) which is resolved via the compose network's DNS.

### Run compose

```bash
sudo nerdctl compose up      # Run services
sudo nerdctl compose down -v # Stop and remove volumes
```

The cgroup manager warning (`cannot set cgroup manager to "systemd"`) is benign - Kata manages cgroups inside its VMs.

## File locations

| Component | Path |
|-----------|------|
| Kata binaries | `/opt/kata/bin/` |
| Kata config | `/opt/kata/share/defaults/kata-containers/` |
| containerd config | `/etc/containerd/config.toml` |
| containerd service | `/etc/systemd/system/containerd.service` |
| nerdctl | `/usr/local/bin/nerdctl` |
| CNI plugins | `/opt/cni/bin/` |

## Troubleshooting

### "System is not capable of running Kata Containers"

Ensure KVM is available:
```bash
ls -la /dev/kvm
```

If missing on bare metal, load the module:
```bash
sudo modprobe kvm_intel  # or kvm_amd
```

If in a VM, enable nested virtualization on the host.

### containerd not starting

Check logs:
```bash
sudo journalctl -u containerd -f
```
