<template>
  <span class="i18n-logo-text flex h-12 items-center gap-2 text-2xl font-extrabold tracking-tight text-gray-900">
    <img
      class="i18n-logo-mark"
      src="/hirameki-mark.webp"
      alt=""
      aria-hidden="true"
      width="128"
      height="128"
    >
    HIRAMEKI.DEV
  </span>
</template>

<script setup lang="ts">
// 日本語以外のページ用のロゴ。共通マークと、
// Google フォント（Montserrat）で装飾した HTML テキストでサイト名 HIRAMEKI.DEV を表示する
useHead({
  link: [
    { rel: 'preconnect', href: 'https://fonts.googleapis.com' },
    { rel: 'preconnect', href: 'https://fonts.gstatic.com', crossorigin: 'anonymous' },
    { rel: 'stylesheet', href: 'https://fonts.googleapis.com/css2?family=Montserrat:wght@800&display=swap' },
  ],
})
</script>

<style scoped>
.i18n-logo-text {
  font-family: 'Montserrat', ui-sans-serif, system-ui, sans-serif;
}
.i18n-logo-mark {
  display: block;
  width: 40px;
  height: 40px;
  flex-shrink: 0;
}
@media (max-width: 360px) {
  .i18n-logo-text {
    font-size: 1.25rem;
  }
}
</style>
