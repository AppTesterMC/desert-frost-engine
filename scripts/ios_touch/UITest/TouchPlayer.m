// Plays a list of steps on an installed app with real (synthesized) touches.
// Run by scripts/ios_touch.py, which passes the paths in TEST_RUNNER_DUNE_*.
// The steps are described there.
#import <XCTest/XCTest.h>

// XCTest's own classes for building touch events (private, but stable for
// years). The public XCUICoordinate has no two-finger touch at a position.
@interface XCPointerEventPath : NSObject
- (instancetype)initForTouchAtPoint:(CGPoint)point offset:(double)offset;
- (void)moveToPoint:(CGPoint)point atOffset:(double)offset;
- (void)liftUpAtOffset:(double)offset;
@end
@interface XCSynthesizedEventRecord : NSObject
- (instancetype)initWithName:(NSString *)name interfaceOrientation:(NSInteger)orientation;
- (void)addPointerEventPath:(XCPointerEventPath *)path;
- (BOOL)synthesizeWithError:(NSError **)error;
@end

@interface TouchPlayer : XCTestCase
@end

@implementation TouchPlayer {
	XCUIApplication *_app;
	NSString *_out, *_log, *_run;
	NSUInteger _logOffset;
	NSInteger _launches;
	CGRect _rect;       // set by a "rect" step; empty: computed
	CGSize _game;       // the game's picture, 320x200
	double _aspect;     // of the picture on the screen
	CGSize _screen;     // points, short side first
	NSDate *_start;
}

- (void)note:(NSString *)text {
	NSString *line = [NSString stringWithFormat:@"%8.2f %@\n", -[_start timeIntervalSinceNow], text];
	NSFileHandle *file = [NSFileHandle fileHandleForWritingAtPath:_run];
	[file seekToEndOfFile];
	[file writeData:[line dataUsingEncoding:NSUTF8StringEncoding]];
	[file closeFile];
}

- (BOOL)landscape {
	return UIDeviceOrientationIsLandscape(XCUIDevice.sharedDevice.orientation);
}

// The screen in points, as the app sees it now.
- (CGSize)screenSize {
	if (_screen.width == 0) {
		CGSize size = XCUIScreen.mainScreen.screenshot.image.size;
		_screen = CGSizeMake(MIN(size.width, size.height), MAX(size.width, size.height));
	}
	return [self landscape] ? CGSizeMake(_screen.height, _screen.width) : _screen;
}

// The frame of ScummVM's view, which holds its two on-screen buttons. It is
// shorter than the screen while the keyboard takes room below.
- (CGRect)viewIn:(id<XCUIElementSnapshot>)element {
	for (id<XCUIElementSnapshot> child in element.children) {
		if (child.elementType == XCUIElementTypeButton && [child.label hasPrefix:@"ic action"])
			return element.frame;
		CGRect found = [self viewIn:child];
		if (!CGRectIsNull(found))
			return found;
	}
	return CGRectNull;
}

// Where ScummVM's iOS backend draws the game: the largest rectangle of the
// picture's aspect, centred in its view and kept below the notch
// (backends/graphics/windowed.h, populateDisplayAreaDrawRect).
- (CGRect)pictureRect {
	if (!CGRectIsEmpty(_rect))
		return _rect;
	NSError *error = nil;
	id<XCUIElementSnapshot> tree = [_app snapshotWithError:&error];
	CGRect view = tree ? [self viewIn:tree] : CGRectNull;
	if (CGRectIsNull(view)) {
		CGSize s = [self screenSize];
		view = CGRectMake(0, 0, s.width, s.height);
		[self note:@"ScummVM's view was not found; using the whole screen"];
	}
	CGFloat w = view.size.width, h = w / _aspect;
	if (h > view.size.height) {
		h = view.size.height;
		w = h * _aspect;
	}
	CGRect r = CGRectMake((view.size.width - w) / 2, (view.size.height - h) / 2, w, h);
	// The notch of the iPhone 14 Pro in portrait.
	if (![self landscape] && [self screenSize].height == 852 && r.origin.y < 59)
		r.origin.y = 59;
	return r;
}

// Two words are game pixels, "pt" and two words are points of the screen.
- (CGPoint)point:(NSArray<NSString *> *)words at:(NSUInteger *)i {
	BOOL points = *i < words.count && [words[*i] isEqualToString:@"pt"];
	if (points)
		(*i)++;
	XCTAssertTrue(*i + 1 < words.count, @"a position is missing: %@", words);
	double x = words[*i].doubleValue, y = words[*i + 1].doubleValue;
	*i += 2;
	if (points)
		return CGPointMake(x, y);
	CGRect r = [self pictureRect];
	[self note:[NSString stringWithFormat:@"picture at %.1f %.1f %.1f x %.1f", r.origin.x, r.origin.y, r.size.width, r.size.height]];
	return CGPointMake(r.origin.x + x * r.size.width / _game.width,
			r.origin.y + y * r.size.height / _game.height);
}

// Synthesized touches are placed on the upright screen whatever the record's
// orientation says (seen on iOS 16.4), so turn the point here.
- (CGPoint)upright:(CGPoint)p {
	CGSize s = [self screenSize];
	switch (XCUIDevice.sharedDevice.orientation) {
	case UIDeviceOrientationLandscapeLeft:
		return CGPointMake(s.height - p.y, p.x);
	case UIDeviceOrientationLandscapeRight:
		return CGPointMake(p.y, s.width - p.x);
	default:
		return p;
	}
}

- (XCPointerEventPath *)finger:(CGPoint)from to:(CGPoint)to start:(double)start seconds:(double)seconds {
	XCPointerEventPath *path = [[NSClassFromString(@"XCPointerEventPath") alloc]
			initForTouchAtPoint:[self upright:from] offset:start];
	if (!CGPointEqualToPoint(from, to))
		[path moveToPoint:[self upright:to] atOffset:start + seconds];
	[path liftUpAtOffset:start + seconds + 0.01];
	return path;
}

- (void)send:(NSArray<XCPointerEventPath *> *)paths {
	XCSynthesizedEventRecord *record = [[NSClassFromString(@"XCSynthesizedEventRecord") alloc]
			initWithName:@"touch" interfaceOrientation:UIInterfaceOrientationPortrait];
	for (XCPointerEventPath *path in paths)
		[record addPointerEventPath:path];
	NSError *error = nil;
	XCTAssertTrue([record synthesizeWithError:&error], @"touch failed: %@", error);
}

// Waits for text in the engine's log, after what an earlier wait has matched.
- (void)waitLog:(NSString *)text seconds:(double)seconds {
	NSDate *end = [NSDate dateWithTimeIntervalSinceNow:seconds];
	for (;;) {
		NSData *data = [NSData dataWithContentsOfFile:_log];
		if (data.length > _logOffset) {
			NSRange found = [data rangeOfData:[text dataUsingEncoding:NSUTF8StringEncoding] options:0
					range:NSMakeRange(_logOffset, data.length - _logOffset)];
			if (found.location != NSNotFound) {
				_logOffset = NSMaxRange(found);
				return;
			}
		}
		if (end.timeIntervalSinceNow < 0)
			break;
		[NSThread sleepForTimeInterval:0.1];
	}
	[self note:[NSString stringWithFormat:@"FAILED: the log never showed \"%@\"", text]];
	[self picture:@"failed"];
	XCTFail(@"the log never showed \"%@\"", text);
}

- (void)picture:(NSString *)name {
	UIImage *image = XCUIScreen.mainScreen.screenshot.image;
	// Draw it upright: in landscape the screenshot only carries a rotation flag.
	UIGraphicsImageRendererFormat *format = [UIGraphicsImageRendererFormat preferredFormat];
	format.scale = image.scale;
	UIGraphicsImageRenderer *renderer = [[UIGraphicsImageRenderer alloc] initWithSize:image.size format:format];
	NSData *png = [renderer PNGDataWithActions:^(UIGraphicsImageRendererContext *context) {
		[image drawAtPoint:CGPointZero];
	}];
	[png writeToFile:[_out stringByAppendingPathComponent:[name stringByAppendingString:@".png"]] atomically:YES];
}

- (void)launch:(NSArray<NSString *> *)arguments {
	// Keep the log of the run before, so that waits only see this one.
	NSFileManager *files = NSFileManager.defaultManager;
	if ([files fileExistsAtPath:_log]) {
		NSString *old = [NSString stringWithFormat:@"%@/dune-ios-%ld.log", _out, (long)_launches];
		[files removeItemAtPath:old error:nil];
		[files moveItemAtPath:_log toPath:old error:nil];
	}
	_launches++;
	_logOffset = 0;
	_app.launchArguments = arguments;
	[_app launch];
}

- (void)step:(NSString *)line {
	NSMutableArray<NSString *> *words = [[line componentsSeparatedByCharactersInSet:
			NSCharacterSet.whitespaceCharacterSet] mutableCopy];
	[words removeObject:@""];
	if (words.count == 0 || [words[0] hasPrefix:@"#"])
		return;
	NSString *verb = words[0];
	NSUInteger i = 1;
	if ([verb isEqualToString:@"tap"] || [verb isEqualToString:@"double-tap"] ||
			[verb isEqualToString:@"long-press"] || [verb isEqualToString:@"two-finger-tap"] ||
			[verb isEqualToString:@"two-finger-double-tap"]) {
		CGPoint p = [self point:words at:&i];
		BOOL two = [verb hasPrefix:@"two-"], twice = [verb hasSuffix:@"double-tap"];
		double seconds = 0.08;
		if ([verb isEqualToString:@"long-press"])
			seconds = (i < words.count ? words[i].doubleValue : 800) / 1000;
		[self note:[NSString stringWithFormat:@"%@ -> pt %.1f %.1f", line, p.x, p.y]];
		NSMutableArray *paths = [NSMutableArray array];
		for (int n = 0; n < (twice ? 2 : 1); n++) {
			for (int f = 0; f < (two ? 2 : 1); f++) {
				CGPoint q = CGPointMake(p.x + (two ? f * 16 - 8 : 0), p.y);
				[paths addObject:[self finger:q to:q start:n * 0.2 seconds:seconds]];
			}
		}
		[self send:paths];
		return;
	}
	if ([verb isEqualToString:@"drag"] || [verb isEqualToString:@"two-finger-drag"]) {
		CGPoint a = [self point:words at:&i], b = [self point:words at:&i];
		double seconds = (i < words.count ? words[i].doubleValue : 500) / 1000;
		[self note:[NSString stringWithFormat:@"%@ -> pt %.1f %.1f to %.1f %.1f", line, a.x, a.y, b.x, b.y]];
		if ([verb isEqualToString:@"drag"])
			[self send:@[[self finger:a to:b start:0 seconds:seconds]]];
		else
			[self send:@[[self finger:CGPointMake(a.x - 20, a.y) to:CGPointMake(b.x - 20, b.y) start:0 seconds:seconds],
					[self finger:CGPointMake(a.x + 20, a.y) to:CGPointMake(b.x + 20, b.y) start:0 seconds:seconds]]];
		return;
	}
	[self note:line];
	if ([verb isEqualToString:@"wait"]) {
		[NSThread sleepForTimeInterval:words[1].doubleValue / 1000];
	} else if ([verb isEqualToString:@"wait-log"]) {
		NSString *rest = [[words subarrayWithRange:NSMakeRange(2, words.count - 2)] componentsJoinedByString:@" "];
		[self waitLog:rest seconds:words[1].doubleValue];
	} else if ([verb isEqualToString:@"tree"]) {
		[_app.debugDescription writeToFile:[_out stringByAppendingPathComponent:@"tree.log"] atomically:YES
				encoding:NSUTF8StringEncoding error:nil];
	} else if ([verb isEqualToString:@"picture"]) {
		[self picture:words[1]];
	} else if ([verb isEqualToString:@"home"]) {
		[XCUIDevice.sharedDevice pressButton:XCUIDeviceButtonHome];
	} else if ([verb isEqualToString:@"activate"]) {
		[_app activate];
	} else if ([verb isEqualToString:@"launch"]) {
		[self launch:[words subarrayWithRange:NSMakeRange(1, words.count - 1)]];
	} else if ([verb isEqualToString:@"terminate"]) {
		[_app terminate];
	} else if ([verb isEqualToString:@"rotate"]) {
		NSDictionary *names = @{ @"portrait": @(UIDeviceOrientationPortrait),
				@"landscape-left": @(UIDeviceOrientationLandscapeLeft),
				@"landscape-right": @(UIDeviceOrientationLandscapeRight) };
		XCTAssertNotNil(names[words[1]], @"unknown orientation: %@", line);
		XCUIDevice.sharedDevice.orientation = [names[words[1]] integerValue];
		[NSThread sleepForTimeInterval:1.0];
	} else if ([verb isEqualToString:@"rect"]) {
		_rect = CGRectMake(words[1].doubleValue, words[2].doubleValue, words[3].doubleValue, words[4].doubleValue);
	} else if ([verb isEqualToString:@"game-size"]) {
		_game = CGSizeMake(words[1].doubleValue, words[2].doubleValue);
		if (_game.height != 200)
			_aspect = _game.width / _game.height;
	} else {
		XCTFail(@"unknown step: %@", line);
	}
}

- (void)testPlay {
	NSDictionary *env = NSProcessInfo.processInfo.environment;
	NSString *steps = env[@"DUNE_STEPS"];
	_out = env[@"DUNE_OUT"];
	_log = env[@"DUNE_LOG"];
	XCTAssertTrue(steps && _out && _log, @"run through scripts/ios_touch.py");
	self.continueAfterFailure = NO;
	_app = [[XCUIApplication alloc] initWithBundleIdentifier:env[@"DUNE_BUNDLE"] ?: @"org.scummvm.scummvm"];
	_run = [_out stringByAppendingPathComponent:@"run.log"];
	[NSFileManager.defaultManager createFileAtPath:_run contents:nil attributes:nil];
	_start = [NSDate date];
	_game = CGSizeMake(320, 200);
	_aspect = env[@"DUNE_ASPECT"] ? [env[@"DUNE_ASPECT"] doubleValue] : 4.0 / 3.0;
	XCUIDevice.sharedDevice.orientation = UIDeviceOrientationPortrait;
	NSString *text = [NSString stringWithContentsOfFile:steps encoding:NSUTF8StringEncoding error:nil];
	XCTAssertNotNil(text, @"cannot read %@", steps);
	for (NSString *line in [text componentsSeparatedByCharactersInSet:NSCharacterSet.newlineCharacterSet])
		[self step:line];
	[self note:@"done"];
}

@end
