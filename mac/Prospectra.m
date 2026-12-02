#import <Cocoa/Cocoa.h>
#import <WebKit/WebKit.h>
#import <unistd.h>

@interface Prospectra : NSObject <NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler>
@property(strong) NSWindow *window;
@property(strong) NSMutableArray<NSWindow *> *evidenceWindows;
@property(strong) WKWebView *webView;
@property(strong) NSTask *service;
@property(strong) NSURL *localURL;
@property BOOL stopping;
@end

@implementation Prospectra
- (void)showError:(NSString *)message {
    NSAlert *alert = [[NSAlert alloc] init];
    alert.messageText = @"PROSPECTRA needs attention";
    alert.informativeText = message;
    [alert runModal];
}

- (void)applicationDidFinishLaunching:(NSNotification *)note {
    [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
    NSMenu *bar = [[NSMenu alloc] init];
    NSMenuItem *appItem = [bar addItemWithTitle:@"" action:nil keyEquivalent:@""];
    NSMenu *appMenu = [[NSMenu alloc] initWithTitle:@"PROSPECTRA"];
    [appMenu addItemWithTitle:@"About PROSPECTRA" action:@selector(orderFrontStandardAboutPanel:) keyEquivalent:@""];
    [appMenu addItem:[NSMenuItem separatorItem]];
    [appMenu addItemWithTitle:@"Hide PROSPECTRA" action:@selector(hide:) keyEquivalent:@"h"];
    [appMenu addItemWithTitle:@"Quit PROSPECTRA" action:@selector(terminate:) keyEquivalent:@"q"];
    appItem.submenu = appMenu;
    NSMenuItem *editItem = [bar addItemWithTitle:@"" action:nil keyEquivalent:@""];
    NSMenu *edit = [[NSMenu alloc] initWithTitle:@"Edit"];
    for (NSArray *entry in @[@[@"Undo",@"undo:",@"z"], @[@"Cut",@"cut:",@"x"], @[@"Copy",@"copy:",@"c"],
                               @[@"Paste",@"paste:",@"v"], @[@"Select All",@"selectAll:",@"a"]]) {
        [edit addItemWithTitle:entry[0] action:NSSelectorFromString(entry[1]) keyEquivalent:entry[2]];
    }
    editItem.submenu = edit;
    NSMenuItem *windowItem = [bar addItemWithTitle:@"" action:nil keyEquivalent:@""];
    NSMenu *windowMenu = [[NSMenu alloc] initWithTitle:@"Window"];
    [windowMenu addItemWithTitle:@"Minimize" action:@selector(performMiniaturize:) keyEquivalent:@"m"];
    [windowMenu addItemWithTitle:@"Close" action:@selector(performClose:) keyEquivalent:@"w"];
    windowItem.submenu = windowMenu;
    NSApp.mainMenu = bar;

    NSRect visible = NSScreen.mainScreen.visibleFrame;
    NSRect frame = NSMakeRect(0, 0, MIN(1320, visible.size.width - 36), MIN(880, visible.size.height - 48));
    self.window = [[NSWindow alloc] initWithContentRect:frame styleMask:
        NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable | NSWindowStyleMaskResizable
        backing:NSBackingStoreBuffered defer:NO];
    self.window.title = @"PROSPECTRA";
    self.window.minSize = NSMakeSize(740, 520);
    [self.window setFrameAutosaveName:@"PROSPECTRA.Main"];
    [self.window center];
    WKWebViewConfiguration *config = [[WKWebViewConfiguration alloc] init];
    [config.userContentController addScriptMessageHandler:self name:@"saveFile"];
    self.webView = [[WKWebView alloc] initWithFrame:frame configuration:config];
    self.webView.navigationDelegate = self;
    self.webView.UIDelegate = self;
    self.evidenceWindows = [NSMutableArray array];
    self.window.contentView = self.webView;
    [self.window makeKeyAndOrderFront:nil];
    [NSApp activateIgnoringOtherApps:YES];

    NSURL *resources = NSBundle.mainBundle.resourceURL;
    self.service = [[NSTask alloc] init];
    self.service.executableURL = [resources URLByAppendingPathComponent:@"python/bin/python3.13"];
    self.service.arguments = @[@"-E", @"-s", @"-B", [[resources URLByAppendingPathComponent:@"service/app.py"] path],
                                @"--port", @"0", @"--no-browser", @"--parent-pid",
                                [NSString stringWithFormat:@"%d", getpid()]];
    NSMutableDictionary *env = [NSProcessInfo.processInfo.environment mutableCopy];
    if (!env[@"SSL_CERT_FILE"]) env[@"SSL_CERT_FILE"] = @"/etc/ssl/cert.pem";
    self.service.environment = env;
    NSPipe *pipe = [NSPipe pipe];
    self.service.standardOutput = pipe;
    self.service.standardInput = [NSFileHandle fileHandleWithNullDevice];
    __weak Prospectra *weakSelf = self;
    self.service.terminationHandler = ^(NSTask *task) {
        dispatch_async(dispatch_get_main_queue(), ^{
            if (weakSelf && !weakSelf.stopping) {
                [weakSelf showError:@"The local service stopped. Reopen PROSPECTRA to continue working in your saved workspace."];
                [NSApp terminate:nil];
            }
        });
    };
    NSError *error;
    if (![self.service launchAndReturnError:&error]) {
        [self showError:error.localizedDescription];
        [NSApp terminate:nil];
        return;
    }
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSData *data = pipe.fileHandleForReading.availableData;
        NSString *line = [[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding]
                          stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        NSURL *url = [NSURL URLWithString:line ?: @""];
        dispatch_async(dispatch_get_main_queue(), ^{
            if ([url.host isEqualToString:@"127.0.0.1"] && [url.scheme isEqualToString:@"http"] && url.port) {
                self.localURL = url;
                [self.webView loadRequest:[NSURLRequest requestWithURL:url]];
            }
        });
    });
}

- (BOOL)isLocal:(NSURL *)url {
    return [url.host isEqual:self.localURL.host] && [url.port isEqual:self.localURL.port] && [url.scheme isEqual:@"http"];
}

- (void)webView:(WKWebView *)view decidePolicyForNavigationAction:(WKNavigationAction *)action
 decisionHandler:(void (^)(WKNavigationActionPolicy))decide {
    NSURL *url = action.request.URL;
    if ([self isLocal:url]) { decide(WKNavigationActionPolicyAllow); return; }
    if (action.navigationType == WKNavigationTypeLinkActivated &&
        ([url.scheme isEqual:@"https"] || [url.scheme isEqual:@"http"])) {
        [NSWorkspace.sharedWorkspace openURL:url];
    }
    decide(WKNavigationActionPolicyCancel);
}

- (WKWebView *)webView:(WKWebView *)view createWebViewWithConfiguration:(WKWebViewConfiguration *)config
   forNavigationAction:(WKNavigationAction *)action windowFeatures:(WKWindowFeatures *)features {
    NSURL *url = action.request.URL;
    if (![self isLocal:url]) {
        if ([url.scheme isEqualToString:@"https"] || [url.scheme isEqualToString:@"http"]) {
            [NSWorkspace.sharedWorkspace openURL:url];
        }
        return nil;
    }
    if (![url.path isEqualToString:@"/demo-source"]) return nil;
    NSWindow *window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,680,520)
        styleMask:NSWindowStyleMaskTitled|NSWindowStyleMaskClosable|NSWindowStyleMaskResizable
        backing:NSBackingStoreBuffered defer:NO];
    WKWebView *page = [[WKWebView alloc] initWithFrame:window.contentView.bounds configuration:config];
    page.navigationDelegate = self;
    window.contentView = page;
    window.title = @"Source evidence";
    window.releasedWhenClosed = NO;
    [self.evidenceWindows addObject:window];
    __weak NSWindow *weakWindow = window;
    [[NSNotificationCenter defaultCenter] addObserverForName:NSWindowWillCloseNotification object:window queue:nil
        usingBlock:^(NSNotification *item) { if (weakWindow) [self.evidenceWindows removeObject:weakWindow]; }];
    [window center];
    [window makeKeyAndOrderFront:nil];
    return page;
}

- (void)userContentController:(WKUserContentController *)controller didReceiveScriptMessage:(WKScriptMessage *)message {
    if (message.webView != self.webView || !message.frameInfo.isMainFrame ||
        ![self isLocal:message.frameInfo.request.URL] || ![message.body isKindOfClass:NSDictionary.class]) return;
    id name = message.body[@"name"], text = message.body[@"text"];
    if (![name isKindOfClass:NSString.class] || ![text isKindOfClass:NSString.class]) return;
    NSSavePanel *panel = [NSSavePanel savePanel];
    panel.nameFieldStringValue = [name lastPathComponent];
    panel.canCreateDirectories = YES;
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result) {
        if (result == NSModalResponseOK) {
            NSError *error = nil;
            if (![text writeToURL:panel.URL atomically:YES encoding:NSUTF8StringEncoding error:&error])
                [self showError:error.localizedDescription];
        }
    }];
}

- (void)webView:(WKWebView *)view runOpenPanelWithParameters:(WKOpenPanelParameters *)parameters
 initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(NSArray<NSURL *> *))finish {
    NSOpenPanel *panel = [NSOpenPanel openPanel];
    panel.canChooseDirectories = NO;
    panel.allowsMultipleSelection = parameters.allowsMultipleSelection;
    [panel beginSheetModalForWindow:view.window completionHandler:^(NSModalResponse response) {
        finish(response == NSModalResponseOK ? panel.URLs : nil);
    }];
}

- (void)webView:(WKWebView *)view runJavaScriptConfirmPanelWithMessage:(NSString *)message
 initiatedByFrame:(WKFrameInfo *)frame completionHandler:(void (^)(BOOL))finish {
    NSAlert *alert = [[NSAlert alloc] init];
    alert.messageText = message;
    [alert addButtonWithTitle:@"Continue"];
    [alert addButtonWithTitle:@"Cancel"];
    [alert beginSheetModalForWindow:view.window completionHandler:^(NSModalResponse response) {
        finish(response == NSAlertFirstButtonReturn);
    }];
}

- (BOOL)applicationShouldTerminateAfterLastWindowClosed:(NSApplication *)sender { return YES; }
- (void)applicationWillTerminate:(NSNotification *)notification {
    self.stopping = YES;
    if (self.service.running) [self.service terminate];
}
@end

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSApplication *app = NSApplication.sharedApplication;
        Prospectra *delegate = [[Prospectra alloc] init];
        app.delegate = delegate;
        [app run];
        (void)delegate;
    }
    return 0;
}
