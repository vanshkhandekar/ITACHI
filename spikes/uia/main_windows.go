//go:build windows

// Spike B: Windows UI Automation via pure-Go COM (go-ole), no CGO.
// Cross-compiles in VM; runtime NOT TESTED until real Windows (PHYS).
// CLSID/IID + vtable offsets per Microsoft UIAutomationClient.h:
//   CUIAutomation CLSID {FF48DBA4-60EF-4201-AA87-54103EEF594E}
//   IUIAutomation IID   {30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}
//   IUIAutomation vtable: IUnknown(3) + CompareElements(3) CompareRuntimeIds(4)
//     GetRootElement(5) ElementFromHandle(6) ElementFromPoint(7)
//     GetFocusedElement(8) ...
//   IUIAutomationElement: IUnknown(3) + SetFocus(3) GetRuntimeId(4)
//     FindFirst(5) FindAll(6) FindFirstBuildCache(7) FindAllBuildCache(8)
//     BuildUpdatedCache(9) GetCurrentPropertyValue(10) ...
package main

import (
	"fmt"
	"syscall"
	"unsafe"

	ole "github.com/go-ole/go-ole"
)

var (
	clsidCUIAutomation = ole.NewGUID("{FF48DBA4-60EF-4201-AA87-54103EEF594E}")
	iidIUIAutomation   = ole.NewGUID("{30CBE57D-D9D0-452A-AB13-7AC5AC4825EE}")
)

const (
	vtGetRootElement = 5  // IUIAutomation::GetRootElement
	vtGetProperty    = 10 // IUIAutomationElement::GetCurrentPropertyValue
	uiaNameProperty  = 30005
	uiaControlType   = 30003
)

func callVtbl(obj uintptr, index int, args ...uintptr) (uintptr, error) {
	vtbl := *(*uintptr)(unsafe.Pointer(obj))
	fn := *(*uintptr)(unsafe.Pointer(vtbl + uintptr(index)*unsafe.Sizeof(uintptr(0))))
	all := append([]uintptr{obj}, args...)
	r, _, _ := syscall.SyscallN(fn, all...)
	if int32(r) < 0 {
		return r, fmt.Errorf("HRESULT 0x%08x", uint32(r))
	}
	return r, nil
}

func main() {
	if err := ole.CoInitializeEx(0, ole.COINIT_APARTMENTTHREADED); err != nil {
		fmt.Println("CoInitializeEx:", err)
		return
	}
	defer ole.CoUninitialize()

	unknown, err := ole.CreateInstance(clsidCUIAutomation, iidIUIAutomation)
	if err != nil {
		fmt.Println("CreateInstance CUIAutomation:", err)
		return
	}
	defer unknown.Release()
	automation := uintptr(unsafe.Pointer(unknown))

	var root uintptr
	if _, err := callVtbl(automation, vtGetRootElement,
		uintptr(unsafe.Pointer(&root))); err != nil {
		fmt.Println("GetRootElement:", err)
		return
	}
	defer (*ole.IUnknown)(unsafe.Pointer(root)).Release()

	var nameVar ole.VARIANT
	if _, err := callVtbl(root, vtGetProperty, uiaNameProperty,
		uintptr(unsafe.Pointer(&nameVar))); err == nil {
		fmt.Println("root element name:", nameVar.ToString())
	}
	fmt.Println("UIA spike OK (desktop root reached)")
}
