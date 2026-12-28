// An empty app: a UI test target needs one of its own. The test drives
// ScummVM, which it opens by its bundle id.
#import <UIKit/UIKit.h>

@interface HostDelegate : UIResponder <UIApplicationDelegate>
@end
@implementation HostDelegate
@end

int main(int argc, char *argv[]) {
	@autoreleasepool {
		return UIApplicationMain(argc, argv, nil, NSStringFromClass([HostDelegate class]));
	}
}
