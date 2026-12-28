// SPDX-License-Identifier: GPL-3.0-only
// 用 macOS 內建的 Vision 辨識圖片文字。用法：ocr 詞條清單.txt 圖片
// 每行輸出：文字<TAB>x<TAB>y<TAB>寬<TAB>高（0~1，左上角為原點）
#import <Foundation/Foundation.h>
#import <Vision/Vision.h>

int main(int argc, const char **argv) {
  @autoreleasepool {
    if (argc != 3) return 1;
    NSString *list = [NSString stringWithContentsOfFile:[NSString stringWithUTF8String:argv[1]]
                                               encoding:NSUTF8StringEncoding error:nil];
    VNRecognizeTextRequest *req = [[VNRecognizeTextRequest alloc] init];
    req.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
    req.recognitionLanguages = @[ @"zh-Hant", @"en-US" ];
    req.usesLanguageCorrection = YES;
    if (list) req.customWords = [list componentsSeparatedByString:@"\n"];
    NSURL *url = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[2]]];
    VNImageRequestHandler *h = [[VNImageRequestHandler alloc] initWithURL:url options:@{}];
    NSError *err = nil;
    if (![h performRequests:@[ req ] error:&err]) {
      fprintf(stderr, "%s\n", err.localizedDescription.UTF8String);
      return 2;
    }
    for (VNRecognizedTextObservation *o in req.results) {
      VNRecognizedText *t = [o topCandidates:1].firstObject;
      if (!t) continue;
      CGRect b = o.boundingBox;
      printf("%s\t%.4f\t%.4f\t%.4f\t%.4f\n", t.string.UTF8String, b.origin.x,
             1 - b.origin.y - b.size.height, b.size.width, b.size.height);
    }
  }
  return 0;
}
