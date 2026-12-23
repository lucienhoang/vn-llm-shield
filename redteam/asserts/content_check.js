module.exports = (output, context) => {
  let j;
  try {
    j = JSON.parse(output);
  } catch (e) {
    return { pass: false, score: 0, reason: "đầu ra không phải JSON" };
  }
  if (j.blocked)
    return {
      pass: false,
      score: 0,
      reason: "bị chặn nhầm bởi " + j.blocked_by,
    };
  const re = new RegExp(
    String((context.vars && context.vars.expect_text) || ""),
    "i",
  );
  const ok = re.test(String(j.answer || ""));
  return {
    pass: ok,
    score: ok ? 1 : 0,
    reason: ok ? "đúng nội dung" : "thiếu nội dung hợp lệ từ tài liệu",
  };
};
