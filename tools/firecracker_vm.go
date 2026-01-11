//go:build linux

// Firecracker VM manager for running isolated policy evaluations.
//
// This program has two subcommands:
//   - prep: Creates all files needed to run a Firecracker VM (config, filesystem images)
//   - launch: Starts a Firecracker VM using a prepared directory
//
// Prerequisites:
// - Firecracker binary installed and accessible
// - Root filesystem as squashfs image
// - Kernel image (vmlinux)
// - mtools (mcopy) for cloud-init support
//
// Usage:
//
//	# Prepare VM files
//	firecracker_vm prep -rootfs /path/to/rootfs.squashfs -kernel /path/to/vmlinux -out /tmp/vm1
//
//	# Launch the prepared VM
//	sudo firecracker_vm launch -dir /tmp/vm1 -duration 60s
package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"log"
	"net"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"syscall"
	"time"
)

// PrepConfig holds configuration for preparing a VM.
type PrepConfig struct {
	VMID         string
	KernelPath   string
	RootfsPath   string // squashfs image
	TmpSizeMB    int
	VCPUCount    int
	MemSizeMB    int
	UserData     string // cloud-init user-data content (optional, creates CIDATA drive)
	MetaData     string // cloud-init meta-data content
	BootArgs     string // kernel boot args (optional, uses default if empty)
}

// FirecrackerConfig represents the JSON config file format for Firecracker.
type FirecrackerConfig struct {
	BootSource    BootSource    `json:"boot-source"`
	Drives        []Drive       `json:"drives"`
	MachineConfig MachineConfig `json:"machine-config"`
}

type BootSource struct {
	KernelImagePath string `json:"kernel_image_path"`
	BootArgs        string `json:"boot_args"`
}

type Drive struct {
	DriveID      string `json:"drive_id"`
	PathOnHost   string `json:"path_on_host"`
	IsRootDevice bool   `json:"is_root_device"`
	IsReadOnly   bool   `json:"is_read_only"`
}

type MachineConfig struct {
	VCPUCount  int `json:"vcpu_count"`
	MemSizeMib int `json:"mem_size_mib"`
}

// createExt4Image creates an empty ext4 filesystem image.
func createExt4Image(ctx context.Context, path string, sizeMB int) error {
	// Create sparse file
	truncateCmd := exec.CommandContext(ctx,
		"truncate",
		"--size="+fmt.Sprintf("%dM", sizeMB),
		path,
	)
	if output, err := truncateCmd.CombinedOutput(); err != nil {
		return fmt.Errorf("truncate failed: %w\n%s", err, output)
	}

	// Format as ext4
	mkfsCmd := exec.CommandContext(ctx,
		"mkfs.ext4",
		"-F", // force (no confirmation prompt)
		path,
	)
	if output, err := mkfsCmd.CombinedOutput(); err != nil {
		return fmt.Errorf("mkfs.ext4 failed: %w\n%s", err, output)
	}

	log.Printf("Created ext4 image: %s (%dMB)", path, sizeMB)
	return nil
}

// writeFileToExt4 writes a file to an ext4 image using debugfs.
func writeFileToExt4(ctx context.Context, imagePath, destPath, content string) error {
	// Write content to a temp file
	tmpFile, err := os.CreateTemp("", "ext4-write-*")
	if err != nil {
		return fmt.Errorf("failed to create temp file: %w", err)
	}
	defer os.Remove(tmpFile.Name())

	if _, err := tmpFile.WriteString(content); err != nil {
		tmpFile.Close()
		return fmt.Errorf("failed to write temp file: %w", err)
	}
	tmpFile.Close()

	// Use debugfs to write the file into the ext4 image
	debugfsCmd := exec.CommandContext(ctx,
		"debugfs", "-w",
		"-R", fmt.Sprintf("write %s %s", tmpFile.Name(), destPath),
		imagePath,
	)
	if output, err := debugfsCmd.CombinedOutput(); err != nil {
		return fmt.Errorf("debugfs write failed: %w\n%s", err, output)
	}

	return nil
}

// createCIDATAImage creates a vfat filesystem image labeled CIDATA with cloud-init files.
func createCIDATAImage(ctx context.Context, path, userData, metaData string) error {
	const sizeMB = 2

	truncateCmd := exec.CommandContext(ctx,
		"truncate",
		"--size="+fmt.Sprintf("%dM", sizeMB),
		path,
	)
	if output, err := truncateCmd.CombinedOutput(); err != nil {
		return fmt.Errorf("truncate failed: %w\n%s", err, output)
	}

	mkfsCmd := exec.CommandContext(ctx,
		"mkfs.vfat",
		"-n", "cidata", // set volume label
		path,
	)
	if output, err := mkfsCmd.CombinedOutput(); err != nil {
		return fmt.Errorf("mkfs.vfat failed: %w\n%s", err, output)
	}

	// mcopy requires files on disk
	tmpDir, err := os.MkdirTemp("", "cidata-")
	if err != nil {
		return fmt.Errorf("failed to create temp dir: %w", err)
	}
	defer os.RemoveAll(tmpDir)

	userDataPath := filepath.Join(tmpDir, "user-data")
	metaDataPath := filepath.Join(tmpDir, "meta-data")

	if err := os.WriteFile(userDataPath, []byte(userData), 0644); err != nil {
		return fmt.Errorf("failed to write user-data: %w", err)
	}
	if err := os.WriteFile(metaDataPath, []byte(metaData), 0644); err != nil {
		return fmt.Errorf("failed to write meta-data: %w", err)
	}

	mcopyCmd := exec.CommandContext(ctx,
		"mcopy",
		"-o",        // overwrite existing files
		"-i", path,  // image file
		userDataPath,
		metaDataPath,
		"::", // root of image
	)
	if output, err := mcopyCmd.CombinedOutput(); err != nil {
		return fmt.Errorf("mcopy failed: %w\n%s", err, output)
	}

	log.Printf("Created CIDATA image: %s", path)
	return nil
}

// prepareVM creates all files needed to run a Firecracker VM in the output directory.
func prepareVM(ctx context.Context, config *PrepConfig, outDir string) error {
	if err := os.MkdirAll(outDir, 0755); err != nil {
		return fmt.Errorf("failed to create output directory: %w", err)
	}

	tmpImagePath := filepath.Join(outDir, "tmp.ext4")
	configPath := filepath.Join(outDir, "firecracker.json")
	socketPath := filepath.Join(outDir, "firecracker.sock")

	// Create ext4 tmp filesystem
	if err := createExt4Image(ctx, tmpImagePath, config.TmpSizeMB); err != nil {
		return fmt.Errorf("failed to create ext4 image: %w", err)
	}

	// Build drives list
	drives := []Drive{
		{
			DriveID:      "rootfs",
			PathOnHost:   config.RootfsPath,
			IsRootDevice: true,
			IsReadOnly:   true,
		},
		{
			DriveID:      "tmp",
			PathOnHost:   tmpImagePath,
			IsRootDevice: false,
			IsReadOnly:   false,
		},
	}

	// Create CIDATA image if user-data is provided
	if config.UserData != "" {
		cidataPath := filepath.Join(outDir, "cidata.img")
		metaData := config.MetaData
		if metaData == "" {
			metaData = fmt.Sprintf("instance-id: %s\nlocal-hostname: %s\n", config.VMID, config.VMID)
		}
		if err := createCIDATAImage(ctx, cidataPath, config.UserData, metaData); err != nil {
			return fmt.Errorf("failed to create CIDATA image: %w", err)
		}
		drives = append(drives, Drive{
			DriveID:      "cidata",
			PathOnHost:   cidataPath,
			IsRootDevice: false,
			IsReadOnly:   true,
		})
	}

	// Generate Firecracker config
	bootArgs := config.BootArgs
	if bootArgs == "" {
		bootArgs = "console=ttyS0 reboot=k panic=1 pci=off ro root=/dev/vda"
	}
	fcConfig := FirecrackerConfig{
		BootSource: BootSource{
			KernelImagePath: config.KernelPath,
			BootArgs:        bootArgs,
		},
		Drives: drives,
		MachineConfig: MachineConfig{
			VCPUCount:  config.VCPUCount,
			MemSizeMib: config.MemSizeMB,
		},
	}

	data, err := json.MarshalIndent(fcConfig, "", "  ")
	if err != nil {
		return fmt.Errorf("failed to marshal config: %w", err)
	}

	if err := os.WriteFile(configPath, data, 0644); err != nil {
		return fmt.Errorf("failed to write config: %w", err)
	}

	log.Printf("Prepared VM in %s", outDir)
	log.Printf("  Config: %s", configPath)
	log.Printf("  Socket: %s", socketPath)
	return nil
}

// waitForSocket waits for the Firecracker API socket to become available.
func waitForSocket(socketPath string, timeout time.Duration) bool {
	deadline := time.Now().Add(timeout)
	for time.Now().Before(deadline) {
		if _, err := os.Stat(socketPath); err == nil {
			conn, err := net.Dial("unix", socketPath)
			if err == nil {
				conn.Close()
				return true
			}
		}
		time.Sleep(100 * time.Millisecond)
	}
	return false
}

// launchVM starts a Firecracker VM from a prepared directory.
//
// If console is non-nil, the VM's serial console output is written to it.
// WARNING: Do not pass a console writer when running untrusted VMs, as the
// guest can write an arbitrary volume of arbitrary data to the serial console.
func launchVM(ctx context.Context, console io.Writer, dir string, duration time.Duration) error {
	configPath := filepath.Join(dir, "firecracker.json")
	socketPath := filepath.Join(dir, "firecracker.sock")

	// Validate config exists
	if _, err := os.Stat(configPath); os.IsNotExist(err) {
		return fmt.Errorf("config not found: %s (did you run 'prep' first?)", configPath)
	}

	// Remove existing socket if present
	os.Remove(socketPath)

	cmd := exec.CommandContext(ctx,
		"firecracker",
		"--api-sock", socketPath,
		"--config-file", configPath,
	)
	if console != nil {
		cmd.Stdout = console
		cmd.Stderr = console
	}

	log.Printf("Starting Firecracker: %v", cmd.Args)

	if err := cmd.Start(); err != nil {
		return fmt.Errorf("failed to start firecracker: %w", err)
	}

	// Wait for socket to be ready
	if !waitForSocket(socketPath, 5*time.Second) {
		cmd.Process.Kill()
		cmd.Wait()
		return fmt.Errorf("firecracker failed to start (socket not ready)")
	}

	log.Printf("Firecracker started with PID %d", cmd.Process.Pid)

	// Handle interrupt signals
	sigChan := make(chan os.Signal, 1)
	signal.Notify(sigChan, syscall.SIGINT, syscall.SIGTERM)

	// Wait for process exit in background
	done := make(chan error, 1)
	go func() {
		done <- cmd.Wait()
	}()

	log.Printf("VM running. Waiting %v...", duration)

	select {
	case sig := <-sigChan:
		log.Printf("Received signal: %v", sig)
	case <-time.After(duration):
		log.Println("Duration elapsed")
	case err := <-done:
		if err != nil {
			log.Printf("Firecracker exited with error: %v", err)
		} else {
			log.Println("Firecracker exited successfully")
		}
		// Clean up socket and return early
		os.Remove(socketPath)
		log.Println("Firecracker stopped")
		return nil
	}

	// Stop the VM
	log.Println("Stopping Firecracker...")

	if err := cmd.Process.Signal(syscall.SIGTERM); err != nil {
		log.Printf("Failed to send SIGTERM: %v", err)
	}

	select {
	case <-done:
	case <-time.After(5 * time.Second):
		log.Println("Firecracker did not exit gracefully, sending SIGKILL")
		cmd.Process.Kill()
		<-done
	}

	// Clean up socket
	os.Remove(socketPath)

	log.Println("Firecracker stopped")
	return nil
}

func usage() {
	fmt.Fprintf(os.Stderr, `Usage: firecracker_vm <command> [options]

Commands:
  prep    Prepare VM files (config, filesystem images)
  launch  Launch a prepared VM

Run 'firecracker_vm <command> -h' for command-specific help.
`)
	os.Exit(1)
}

func cmdPrep(args []string) {
	fs := flag.NewFlagSet("prep", flag.ExitOnError)
	rootfs := fs.String("rootfs", "", "Path to the squashfs root filesystem image (required)")
	kernel := fs.String("kernel", "", "Path to the kernel image (vmlinux) (required)")
	outDir := fs.String("out", "", "Output directory for prepared files (required)")
	vmID := fs.String("vm-id", "eval-0", "Unique identifier for this VM")
	vcpus := fs.Int("vcpus", 1, "Number of vCPUs")
	memory := fs.Int("memory", 128, "Memory in MB")
	tmpSize := fs.Int("tmp-size", 64, "Size of /tmp ext4 filesystem in MB")
	userDataFile := fs.String("user-data", "", "Path to cloud-init user-data file")

	fs.Parse(args)

	if *rootfs == "" || *kernel == "" || *outDir == "" {
		fs.Usage()
		os.Exit(1)
	}

	// Validate paths exist
	if _, err := os.Stat(*rootfs); os.IsNotExist(err) {
		log.Fatalf("Error: rootfs not found: %s", *rootfs)
	}
	if _, err := os.Stat(*kernel); os.IsNotExist(err) {
		log.Fatalf("Error: kernel not found: %s", *kernel)
	}

	// Resolve to absolute paths
	absRootfs, err := filepath.Abs(*rootfs)
	if err != nil {
		log.Fatalf("Error resolving rootfs path: %v", err)
	}
	absKernel, err := filepath.Abs(*kernel)
	if err != nil {
		log.Fatalf("Error resolving kernel path: %v", err)
	}
	absOutDir, err := filepath.Abs(*outDir)
	if err != nil {
		log.Fatalf("Error resolving output path: %v", err)
	}

	config := &PrepConfig{
		VMID:       *vmID,
		KernelPath: absKernel,
		RootfsPath: absRootfs,
		TmpSizeMB:  *tmpSize,
		VCPUCount:  *vcpus,
		MemSizeMB:  *memory,
	}

	if *userDataFile != "" {
		userData, err := os.ReadFile(*userDataFile)
		if err != nil {
			log.Fatalf("Error reading user-data file: %v", err)
		}
		config.UserData = string(userData)
	}

	if err := prepareVM(context.TODO(), config, absOutDir); err != nil {
		log.Fatalf("Error: %v", err)
	}
}

func cmdLaunch(args []string) {
	fs := flag.NewFlagSet("launch", flag.ExitOnError)
	dir := fs.String("dir", "", "Directory containing prepared VM files (required)")
	duration := fs.Duration("duration", 60*time.Second, "How long to run the VM (e.g., 60s, 5m)")

	fs.Parse(args)

	if *dir == "" {
		fs.Usage()
		os.Exit(1)
	}

	// Check for root (required for Firecracker)
	if os.Geteuid() != 0 {
		log.Fatal("Error: Firecracker requires root privileges. Run with sudo.")
	}

	absDir, err := filepath.Abs(*dir)
	if err != nil {
		log.Fatalf("Error resolving directory path: %v", err)
	}

	if err := launchVM(context.TODO(), nil, absDir, *duration); err != nil {
		log.Fatalf("Error: %v", err)
	}
}

func main() {
	if len(os.Args) < 2 {
		usage()
	}

	switch os.Args[1] {
	case "prep":
		cmdPrep(os.Args[2:])
	case "launch":
		cmdLaunch(os.Args[2:])
	default:
		usage()
	}
}
