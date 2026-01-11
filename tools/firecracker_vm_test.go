//go:build linux

// Tests require mtools and dosfstools packages:
//
//	sudo apt-get install mtools dosfstools
//
// Integration tests additionally require:
//   - firecracker binary in PATH
//   - /dev/kvm accessible
//   - root privileges (sudo)
//
// Quick setup for integration tests on Ubuntu x86_64 (tested with firecracker v1.14.0).
// See https://github.com/firecracker-microvm/firecracker/blob/main/docs/getting-started.md
// for the full guide.
//
// Build the test binary (from this directory, on any OS):
//
//	GOOS=linux GOARCH=amd64 go test -c -o firecracker_vm.test
//
// On the Linux target machine, install firecracker and download kernel/rootfs:
//
//	cd /tmp
//	curl -L https://github.com/firecracker-microvm/firecracker/releases/download/v1.14.0/firecracker-v1.14.0-x86_64.tgz | tar -xz
//	sudo mv release-v1.14.0-x86_64/firecracker-v1.14.0-x86_64 /usr/local/bin/firecracker
//	rm -rf release-v1.14.0-x86_64
//	wget -O /tmp/vmlinux https://s3.amazonaws.com/spec.ccfc.min/firecracker-ci/v1.14/x86_64/vmlinux-6.1.155
//	wget -O /tmp/ubuntu.squashfs https://s3.amazonaws.com/spec.ccfc.min/firecracker-ci/v1.14/x86_64/ubuntu-24.04.squashfs
//
// Run the integration test (after scp'ing firecracker_vm.test to the target):
//
//	sudo TEST_ROOTFS=/tmp/ubuntu.squashfs TEST_KERNEL=/tmp/vmlinux ./firecracker_vm.test -test.v -test.run=TestFirecrackerIntegration

package main

import (
	"bytes"
	"context"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// requiresMtools skips the test if mtools (mcopy, mdir, minfo) and mkfs.vfat
// are not available. These are needed to create and inspect vfat images.
func requiresMtools(t *testing.T) {
	t.Helper()
	for _, tool := range []string{"mcopy", "mdir", "minfo", "mkfs.vfat"} {
		if _, err := exec.LookPath(tool); err != nil {
			t.Skipf("%s not found, skipping test", tool)
		}
	}
}

// requiresFirecracker skips the test if firecracker cannot be run.
// This checks for the firecracker binary, /dev/kvm, and root privileges.
func requiresFirecracker(t *testing.T) {
	t.Helper()
	if _, err := exec.LookPath("firecracker"); err != nil {
		t.Skip("firecracker not found, skipping test")
	}
	if _, err := os.Stat("/dev/kvm"); err != nil {
		t.Skip("/dev/kvm not available, skipping test")
	}
	if os.Geteuid() != 0 {
		t.Skip("root privileges required, skipping test")
	}
}

// ext4FileExists checks if a file exists in an ext4 image using debugfs.
// debugfs always returns exit code 0, so we parse the output to detect errors.
func ext4FileExists(ctx context.Context, imagePath, filePath string) (bool, error) {
	cmd := exec.CommandContext(ctx, "debugfs", "-R", "stat "+filePath, imagePath)
	output, err := cmd.CombinedOutput()
	if err != nil {
		return false, fmt.Errorf("debugfs failed: %w\n%s", err, output)
	}
	// debugfs prints "File not found by ext2_lookup" when file doesn't exist
	if strings.Contains(string(output), "File not found") {
		return false, nil
	}
	// Check for other error patterns
	if strings.Contains(string(output), "Bad magic number") {
		return false, fmt.Errorf("not a valid ext2/3/4 filesystem: %s", output)
	}
	// If we see an Inode line, the file exists
	if strings.Contains(string(output), "Inode:") {
		return true, nil
	}
	// Unexpected output
	return false, fmt.Errorf("unexpected debugfs output: %s", output)
}

// requiresExt4Tools skips the test if debugfs and mkfs.ext4 are not available.
func requiresExt4Tools(t *testing.T) {
	t.Helper()
	for _, tool := range []string{"debugfs", "mkfs.ext4"} {
		if _, err := exec.LookPath(tool); err != nil {
			t.Skipf("%s not found, skipping test", tool)
		}
	}
}

func TestExt4FileExists(t *testing.T) {
	requiresExt4Tools(t)

	tmpDir := t.TempDir()
	imgPath := filepath.Join(tmpDir, "test.ext4")

	// Create a small ext4 image with a test file
	if err := createExt4Image(t.Context(), imgPath, 4); err != nil {
		t.Fatalf("failed to create ext4 image: %v", err)
	}

	// lost+found should exist in a fresh ext4 filesystem
	exists, err := ext4FileExists(t.Context(), imgPath, "/lost+found")
	if err != nil {
		t.Fatalf("ext4FileExists error: %v", err)
	}
	if !exists {
		t.Error("expected /lost+found to exist")
	}

	// A non-existent file should return false, nil
	exists, err = ext4FileExists(t.Context(), imgPath, "/does-not-exist")
	if err != nil {
		t.Fatalf("ext4FileExists error for missing file: %v", err)
	}
	if exists {
		t.Error("expected /does-not-exist to not exist")
	}

	// An invalid image should return an error
	invalidPath := filepath.Join(tmpDir, "invalid.img")
	if err := os.WriteFile(invalidPath, []byte("not an ext4 image"), 0644); err != nil {
		t.Fatalf("failed to write invalid image: %v", err)
	}
	_, err = ext4FileExists(t.Context(), invalidPath, "/anything")
	if err == nil {
		t.Error("expected error for invalid image")
	}
}

func TestCreateCIDATAImage(t *testing.T) {
	requiresMtools(t)

	tmpDir := t.TempDir()
	imgPath := filepath.Join(tmpDir, "cidata.img")

	userData := "#!/bin/bash\necho hello\n"
	metaData := "instance-id: test-123\nlocal-hostname: testvm\n"

	err := createCIDATAImage(t.Context(), imgPath, userData, metaData)
	if err != nil {
		t.Fatalf("createCIDATAImage failed: %v", err)
	}

	// Verify image exists
	info, err := os.Stat(imgPath)
	if err != nil {
		t.Fatalf("image not created: %v", err)
	}
	if info.Size() != 2*1024*1024 {
		t.Errorf("expected 2MB image, got %d bytes", info.Size())
	}

	// Verify label using file command or minfo
	minfoCmd := exec.CommandContext(t.Context(), "minfo", "-i", imgPath)
	output, err := minfoCmd.CombinedOutput()
	if err != nil {
		t.Fatalf("minfo failed: %v\n%s", err, output)
	}
	if !strings.Contains(string(output), "cidata") && !strings.Contains(string(output), "CIDATA") {
		t.Errorf("expected label 'cidata' in minfo output:\n%s", output)
	}

	// Extract and verify user-data
	extractDir := filepath.Join(tmpDir, "extracted")
	if err := os.MkdirAll(extractDir, 0755); err != nil {
		t.Fatalf("failed to create extract dir: %v", err)
	}

	mcopyCmd := exec.CommandContext(t.Context(), "mcopy", "-i", imgPath, "::user-data", filepath.Join(extractDir, "user-data"))
	if output, err := mcopyCmd.CombinedOutput(); err != nil {
		t.Fatalf("mcopy user-data failed: %v\n%s", err, output)
	}

	extractedUserData, err := os.ReadFile(filepath.Join(extractDir, "user-data"))
	if err != nil {
		t.Fatalf("failed to read extracted user-data: %v", err)
	}
	if string(extractedUserData) != userData {
		t.Errorf("user-data mismatch:\ngot:  %q\nwant: %q", extractedUserData, userData)
	}

	// Extract and verify meta-data
	mcopyCmd = exec.CommandContext(t.Context(), "mcopy", "-i", imgPath, "::meta-data", filepath.Join(extractDir, "meta-data"))
	if output, err := mcopyCmd.CombinedOutput(); err != nil {
		t.Fatalf("mcopy meta-data failed: %v\n%s", err, output)
	}

	extractedMetaData, err := os.ReadFile(filepath.Join(extractDir, "meta-data"))
	if err != nil {
		t.Fatalf("failed to read extracted meta-data: %v", err)
	}
	if string(extractedMetaData) != metaData {
		t.Errorf("meta-data mismatch:\ngot:  %q\nwant: %q", extractedMetaData, metaData)
	}
}

func TestCreateCIDATAImage_EmptyUserData(t *testing.T) {
	requiresMtools(t)

	tmpDir := t.TempDir()
	imgPath := filepath.Join(tmpDir, "cidata.img")

	// Empty user-data is valid (cloud-init handles it)
	err := createCIDATAImage(t.Context(), imgPath, "", "instance-id: test\n")
	if err != nil {
		t.Fatalf("createCIDATAImage with empty user-data failed: %v", err)
	}

	// Verify files exist in image
	mdir := exec.CommandContext(t.Context(), "mdir", "-i", imgPath)
	output, err := mdir.CombinedOutput()
	if err != nil {
		t.Fatalf("mdir failed: %v\n%s", err, output)
	}
	if !strings.Contains(string(output), "user-data") {
		t.Errorf("user-data not found in image:\n%s", output)
	}
	if !strings.Contains(string(output), "meta-data") {
		t.Errorf("meta-data not found in image:\n%s", output)
	}
}

func TestCreateCIDATAImage_LargeUserData(t *testing.T) {
	requiresMtools(t)

	tmpDir := t.TempDir()
	imgPath := filepath.Join(tmpDir, "cidata.img")

	// Create a ~1MB user-data (should fit in 2MB image)
	largeUserData := "#!/bin/bash\n" + strings.Repeat("echo hello\n", 100000)
	metaData := "instance-id: large-test\n"

	err := createCIDATAImage(t.Context(), imgPath, largeUserData, metaData)
	if err != nil {
		t.Fatalf("createCIDATAImage with large user-data failed: %v", err)
	}

	// Verify we can extract it back
	extractDir := filepath.Join(tmpDir, "extracted")
	os.MkdirAll(extractDir, 0755)

	mcopyCmd := exec.CommandContext(t.Context(), "mcopy", "-i", imgPath, "::user-data", filepath.Join(extractDir, "user-data"))
	if output, err := mcopyCmd.CombinedOutput(); err != nil {
		t.Fatalf("mcopy failed: %v\n%s", err, output)
	}

	extracted, err := os.ReadFile(filepath.Join(extractDir, "user-data"))
	if err != nil {
		t.Fatalf("failed to read extracted file: %v", err)
	}
	if string(extracted) != largeUserData {
		t.Errorf("large user-data mismatch: got %d bytes, want %d bytes", len(extracted), len(largeUserData))
	}
}

func TestFirecrackerIntegration(t *testing.T) {
	requiresMtools(t)
	requiresFirecracker(t)

	// These paths must be provided via environment variables
	rootfsPath := os.Getenv("TEST_ROOTFS")
	kernelPath := os.Getenv("TEST_KERNEL")
	if rootfsPath == "" || kernelPath == "" {
		t.Skip("TEST_ROOTFS and TEST_KERNEL environment variables required")
	}

	tmpDir := t.TempDir()
	outDir := filepath.Join(tmpDir, "vm")

	// Use multiple systemd.run= to execute commands in sequence.
	// Each systemd.run= adds an ExecStart= line to the generated service.
	config := &PrepConfig{
		VMID:       "integration-test",
		KernelPath: kernelPath,
		RootfsPath: rootfsPath,
		TmpSizeMB:  16,
		VCPUCount:  1,
		MemSizeMB:  256,
		BootArgs:   `console=ttyS0 reboot=k panic=1 pci=off ro root=/dev/vda systemd.run="mount /dev/vdb /run" systemd.run="touch /run/vm-was-here" systemd.run=sync systemd.run_success_action=reboot`,
	}

	if err := prepareVM(t.Context(), config, outDir); err != nil {
		t.Fatalf("prepareVM failed: %v", err)
	}

	// Verify marker file does not exist before launching VM
	tmpImagePath := filepath.Join(outDir, "tmp.ext4")
	exists, err := ext4FileExists(t.Context(), tmpImagePath, "/vm-was-here")
	if err != nil {
		t.Fatalf("failed to check for marker file before launch: %v", err)
	}
	if exists {
		t.Fatalf("marker file /vm-was-here should not exist before VM launch")
	}

	// Launch VM with a timeout
	var console bytes.Buffer
	if err := launchVM(t.Context(), &console, outDir, 10*time.Second); err != nil {
		t.Fatalf("launchVM failed: %v\nConsole output:\n%s", err, console.String())
	}
	t.Logf("Console output:\n%s", console.String())

	// Verify marker file exists after VM ran
	exists, err = ext4FileExists(t.Context(), tmpImagePath, "/vm-was-here")
	if err != nil {
		t.Fatalf("failed to check for marker file: %v", err)
	}
	if !exists {
		t.Errorf("marker file /vm-was-here not found in ext4 image")
	}
}
